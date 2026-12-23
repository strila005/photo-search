"""Adds a folder to the search. Photos stay where they are; the scan starts only after confirmation."""

import sys, os, collections, shutil, statistics, subprocess
from common import *
from folder_ui import *


def plan(db, root):
    ok, seen, vid, cloud, denied = walk(root)
    k0 = key(root)[0]
    K = (lambda p: k0.rstrip("/") + p[len(root.rstrip("/")) :]) if is_ext(k0) else lambda p: p
    top = any((nfc(x) == nfc(root) for x in denied if x))
    known = {nfc(r[0]) for r in db.execute("SELECT path FROM files WHERE missing=0")}
    new = {p: v[0] for p, v in ok.items() if nfc(K(p)) not in known}
    cnt = collections.Counter(new.values())
    sizes = {r[0] for r in db.execute("SELECT DISTINCT size FROM files WHERE vec IS NOT NULL")}
    have = {r[0] for r in db.execute("SELECT f.hash FROM files f JOIN descs d USING(id) WHERE d.error IS NULL AND f.hash IS NOT NULL")}
    uniq = 0
    for p, s in new.items():
        if cnt[s] == 1 and s not in sizes:
            uniq += 1
            continue
        try:
            h = sha(p)
        except OSError:
            uniq += 1
            continue
        if h not in have:
            uniq += 1
            have.add(h)
    ts = [r[0] for r in db.execute("SELECT t FROM descs WHERE error IS NULL AND t>0")]
    sec = statistics.median(ts) if ts else 20
    n = max(1, db.execute("SELECT count(*) FROM files").fetchone()[0])
    kb = (os.path.getsize(DATA + "/library.db") + sum((e.stat().st_size for e in os.scandir(THUMBS)))) / n
    return {
        "new": len(new),
        "already": len(ok) - len(new),
        "dup": len(new) - uniq,
        "todo": uniq,
        "video": vid,
        "icloud": cloud,
        "denied": len(denied),
        "no_access": top,
        "seconds": uniq * (sec + 0.25),
        "bytes": len(new) * kb,
        "free": shutil.disk_usage(DATA).free,
    }


def dur(s):
    return T["under_minute"] if s < 60 else t("minutes", n=round(s / 60)) if s < 5400 else t("hours", n=round(s / 3600))


def size(b):
    return t("gb", n=f"{b / 1e9:.1f}") if b >= 1e9 else t("mb", n=max(1, round(b / 1000000.0)))


def text(root, p):
    L = [t("plan_folder", name=os.path.basename(root)), "", t("plan_new", n=p["new"])]
    if p["dup"]:
        L.append(t("plan_dup", n=p["dup"]))
    if p["already"]:
        L.append(t("plan_already", n=p["already"]))
    if p["video"]:
        L.append(t("plan_video", n=p["video"]))
    if p["icloud"]:
        L.append(t("plan_icloud", n=p["icloud"]))
    if p["denied"]:
        L.append(t("plan_denied", n=p["denied"]))
    if is_ext(key(root)[0]):
        L += ["", T["plan_external"]]
    L += ["", t("plan_time", t=dur(p["seconds"])), t("plan_space", size=size(p["bytes"]), free=f"{p['free'] / 1e9:.0f}"), "", T["plan_note"]]
    return "\n".join(L)


def refuse(db, root):
    if not os.path.isdir(root):
        return T["no_folder"]
    if inside(root, BASE) or inside(BASE, root) or inside(root, os.path.expanduser("~/Library")):
        return T["service_folder"]
    if root.lower().endswith((".photoslibrary", ".aplibrary")):
        return T["photos_library"]
    if any((inside(key(root)[0], f) for f in folders(db))):
        return T["already_added"]


def add(db, root):
    k, name = key(root)
    if is_ext(k):
        db.execute("INSERT OR REPLACE INTO volumes VALUES(?,?)", (vid(k), name))
    db.execute("INSERT OR IGNORE INTO folders VALUES(?,?)", (k if is_ext(k) else root, time.time()))
    db.commit()
    return k


def main():
    root = pick_folder()
    if not root:
        return print(T["cancelled"])
    root = root.rstrip("/") or "/"
    db = connect()
    w = refuse(db, root)
    if w:
        tell(w)
        return print(w)
    print(T["counting"])
    p = plan(db, root)
    if p["no_access"]:
        w = T["no_access"]
        tell(w)
        return print(w)
    if not p["new"]:
        w = t("nothing_new_icloud", n=p["icloud"]) if p["icloud"] else T["nothing_new"]
        tell(w)
        return print(w)
    if not ask(text(root, p), T["add_and_scan"]):
        return print(T["cancelled"])
    add(db, root)
    db.close()
    subprocess.run([sys.executable, APP + "/start_scan.py"])
    print(T["added"])


if __name__ == "__main__":
    main()
