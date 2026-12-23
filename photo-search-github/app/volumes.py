"""External disks. The database stores paths as vol://<id>/<path on disk>, so the disk name and mount point do not matter. Nothing is written to the disk."""

import os, ctypes, subprocess, plistlib, hashlib, time, threading, unicodedata

_L = threading.RLock()
_info = {}
_tab = ({}, 0.0)


class _S(ctypes.Structure):
    _fields_ = (
        [("bsize", ctypes.c_uint32), ("iosize", ctypes.c_int32)]
        + [(x, ctypes.c_uint64) for x in ("blocks", "bfree", "bavail", "files", "ffree")]
        + [("fsid", ctypes.c_int32 * 2)]
        + [(x, ctypes.c_uint32) for x in ("owner", "type", "flags", "sub")]
        + [
            ("fs", ctypes.c_char * 16),
            ("on", ctypes.c_char * 1024),
            ("frm", ctypes.c_char * 1024),
            ("fext", ctypes.c_uint32),
            ("res", ctypes.c_uint32 * 7),
        ]
    )


_c = ctypes.CDLL(None)


def _mounts():
    """[(device, mount point, type)] straight from the system: the mount command garbles non-Latin names"""
    with _L:
        p = ctypes.POINTER(_S)()
        n = _c.getmntinfo(ctypes.byref(p), 2)
        return [(os.fsdecode(p[i].frm), os.fsdecode(p[i].on), p[i].fs.decode()) for i in range(n)]


def _ident(dev, mp):
    try:
        d = plistlib.loads(subprocess.run(["/usr/sbin/diskutil", "info", "-plist", mp], capture_output=True, timeout=20).stdout)
    except Exception:
        d = {}
    if d.get("VolumeUUID"):
        return (d["VolumeUUID"], d.get("VolumeName") or os.path.basename(mp))
    # No UUID: use name, size and type.
    if d.get("DeviceIdentifier"):
        return (
            "noid-" + hashlib.sha256(f"{d.get('VolumeName')}|{d.get('TotalSize')}|{d.get('FilesystemType')}".encode()).hexdigest()[:24],
            d.get("VolumeName") or os.path.basename(mp),
        )
    # Network folder: use its address.
    return ("net-" + hashlib.sha256(dev.encode()).hexdigest()[:24], os.path.basename(mp))


def table(fresh=False):
    """{id: (mount point, name)} for the disks connected now"""
    global _tab
    with _L:
        if not fresh and time.monotonic() - _tab[1] < 2:
            return _tab[0]
        out = {}
        keys = set()
        for dev, mp, opt in _mounts():
            if mp == "/" or mp.startswith(("/System/", "/dev", "/private/var/", "/Library/Developer")) or opt in ("autofs", "devfs"):
                continue
            try:
                s = os.stat(mp)
            except OSError:
                continue
            k = (dev, mp, s.st_dev, getattr(s, "st_birthtime", 0))
            keys.add(k)
            if k not in _info:
                _info[k] = _ident(dev, mp)
            i, n = _info[k]
            out.setdefault(i, (mp, n))
        for k in set(_info) - keys:
            del _info[k]
        _tab = (out, time.monotonic())
        return out


def is_ext(p):
    return p.startswith("vol://")


def vid(p):
    return p[6:].split("/", 1)[0]


def online(p, fresh=False):
    return not is_ext(p) or vid(p) in table(fresh)


def real(p):
    """Real path, or None if the disk is not connected."""
    if not is_ext(p):
        return p
    i, _, r = p[6:].partition("/")
    t = table().get(i)
    return None if not t else os.path.join(t[0], r) if r else t[0]


def key(p):
    """Real path -> database path and disk name."""
    p = os.path.realpath(p)
    best = None
    N = lambda x: unicodedata.normalize("NFC", x)
    for i, (mp, n) in table(True).items():
        m = os.path.realpath(mp).rstrip("/")
        if (N(p) == N(m) or N(p).startswith(N(m) + "/")) and (not best or len(m) > len(best[1])):
            best = (i, m, n)
    # exFAT and FAT return names in another Unicode form, so cut by number of parts, not letters.
    return (p, None) if not best else ("vol://" + best[0] + "/" + "/".join(p.split("/")[len(best[1].split("/")) :]), best[2])


def there(p):
    """Is the file really available right now?"""
    if not online(p, True):
        return False
    r = real(p)
    return bool(r) and os.path.exists(r)
