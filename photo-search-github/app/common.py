"""Shared code: database, folder walking, image loading."""

import os, json, sqlite3, time, functools, ctypes, hashlib, unicodedata, urllib.request
from settings import *
from i18n import STRINGS
from words import *
from volumes import is_ext, vid, online, real, key, there, table

T = STRINGS[LANG]


def t(k, **v):
    return T[k].format(**v)


EXT = {".jpg", ".jpeg", ".heic", ".png", ".webp"}
open_local = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
os.environ.update(HF_HOME=DATA + "/hf", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false", DO_NOT_TRACK="1")
# Stop macOS from downloading files from iCloud when this program reads them.
try:
    ctypes.CDLL(None).setiopolicy_np(3, 0, 1)
except Exception:
    pass
DATALESS = 0x40000000
VIDEO = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".3gp", ".webm", ".mts", ".wmv"}


def nfc(s):
    return unicodedata.normalize("NFC", s)


def inside(p, root):
    return nfc(p) == nfc(root) or nfc(p).startswith(nfc(root).rstrip("/") + "/")


def volname(db, p):
    return (db.execute("SELECT name FROM volumes WHERE id=?", (vid(p),)).fetchone() or [T["unnamed"]])[0] if is_ext(p) else None


def folders(db):
    return [r[0] for r in db.execute("SELECT path FROM folders ORDER BY added,path")]


def walk(root):
    """-> (files {path: (size, mtime)}, all paths seen, videos, iCloud placeholders, folders without access)"""
    ok = {}
    seen = set()
    vid = cloud = 0
    denied = []
    skip = (BASE, os.path.expanduser("~/Library"))

    def bad(e):
        denied.append(e.filename)

    for d, ds, fs in os.walk(root, onerror=bad):
        keep = []
        for x in ds:
            p = os.path.join(d, x)
            if (
                x.startswith(".")
                or x in ("System Volume Information", "$RECYCLE.BIN", "Backups.backupdb")
                or x.lower().endswith((".photoslibrary", ".app", ".bundle", ".aplibrary", ".backup", ".inprogress", ".previous"))
                or (p in skip)
            ):
                continue
            try:
                fl = os.lstat(p).st_flags
            except OSError:
                continue
            if fl & DATALESS:
                cloud += 1
                seen.add(p + "/")
                continue
            keep.append(x)
        ds[:] = keep
        for f in fs:
            e = os.path.splitext(f)[1].lower()
            if f.startswith("."):
                if e == ".icloud" and os.path.splitext(f[:-7])[1].lower() in EXT:
                    cloud += 1
                    seen.add(os.path.join(d, f[1:-7]))
                continue
            if e in VIDEO:
                vid += 1
                continue
            if e not in EXT:
                continue
            p = os.path.join(d, f)
            try:
                s = os.stat(p)
            except OSError:
                continue
            seen.add(p)
            if s.st_flags & DATALESS:
                cloud += 1
            else:
                ok[p] = (s.st_size, s.st_mtime)
    return (ok, seen, vid, cloud, denied)


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def connect():
    db = sqlite3.connect(DATA + "/library.db", timeout=60)
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(
        """CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY,path TEXT UNIQUE,size INT,mtime REAL,w INT,h INT,taken TEXT,lat REAL,lon REAL,ocr TEXT,
            vec BLOB,error TEXT,missing INT DEFAULT 0,t_ocr REAL,t_vec REAL,ts REAL);
            CREATE TABLE IF NOT EXISTS descs(id INTEGER PRIMARY KEY,model TEXT,description TEXT,keywords TEXT,t REAL,error TEXT,attempts INT DEFAULT 0,ts REAL);
            CREATE TABLE IF NOT EXISTS folders(path TEXT PRIMARY KEY,added REAL);
            CREATE TABLE IF NOT EXISTS volumes(id TEXT PRIMARY KEY,name TEXT);
            CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v INT);"""
    )
    if "hash" not in {r[1] for r in db.execute("PRAGMA table_info(files)")}:
        db.execute("ALTER TABLE files ADD COLUMN hash TEXT")
    db.execute("CREATE INDEX IF NOT EXISTS fh ON files(hash)")
    db.commit()
    return db


def new_id(db):
    """Ids are never reused, even after a folder is removed."""
    n = (
        max(
            db.execute("SELECT coalesce(max(id),0) FROM files").fetchone()[0],
            (db.execute("SELECT v FROM meta WHERE k='last_id'").fetchone() or [0])[0],
        )
        + 1
    )
    db.execute("INSERT OR REPLACE INTO meta VALUES('last_id',?)", (n,))
    return n


def open_image(p, n):
    from PIL import Image, ImageOps, ImageFile

    ImageFile.LOAD_TRUNCATED_IMAGES = True
    import pillow_heif

    pillow_heif.register_heif_opener()
    im = Image.open(p)
    im.draft("RGB", (n * 2, n * 2))
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.getchannel("A"))
        im = bg
    im = im.convert("RGB")
    im.thumbnail((n, n))
    return im
