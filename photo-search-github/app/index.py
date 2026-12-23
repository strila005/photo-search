"""Quick index: text, date, SigLIP 2 vector, thumbnail. Only new and changed files are processed."""

import os, json, subprocess, time, tempfile, re, statistics as st
from common import *

os.umask(0o077)
os.makedirs(THUMBS, exist_ok=True)
db = connect()
t0 = time.time()
import shutil

seen = {}
present = set()
roots = []
off = 0
cloud = 0
# The same name in different Unicode forms is the same file.
cn = {nfc(p): p for p, in db.execute("SELECT path FROM files")}
canon = lambda p: cn.setdefault(nfc(p), p)
# Folders that could not be read: nothing is decided about their files.
broken = []
allold = [p for p, in db.execute("SELECT path FROM files WHERE missing=0")]
for r in folders(db):
    R = real(r) if online(r, True) else None
    if not R or not os.path.isdir(R):
        off += 1
        continue
    ok_, sn, _, c, den = walk(R)
    v = (lambda p, r=r, R=R: r.rstrip("/") + p[len(R.rstrip("/")) :]) if is_ext(r) else lambda p: p
    if not online(r, True) or real(r) != R or any((nfc(x) == nfc(R) for x in den if x)):
        off += 1
        continue
    ok_ = {canon(v(p)): t for p, t in ok_.items()}
    sn = {canon(v(p)) for p in sn}
    mine = [p for p in allold if inside(p, r)]
    # Looks like a different disk.
    if is_ext(r) and mine and (not sn & set(mine)):
        off += 1
        continue
    if is_ext(r):
        db.execute("INSERT OR REPLACE INTO volumes VALUES(?,?)", (vid(r), table()[vid(r)][1]))
    cloud += c
    roots.append(r)
    seen.update(ok_)
    present |= sn
    broken += [v(x) for x in den if x]
old = {p: (i, s, m, h, ms) for i, p, s, m, h, ms in db.execute("SELECT id,path,size,mtime,hash,missing FROM files")}
for p, (s, m) in seen.items():
    if p not in old:
        db.execute("INSERT INTO files(id,path,size,mtime,ts) VALUES(?,?,?,?,?)", (new_id(db), p, s, m, time.time()))
    elif old[p][1] != s or abs(old[p][2] - m) > 2:
        i = old[p][0]
        # Only the time changed (happens on FAT/exFAT): compare the contents.
        if old[p][1] == s and old[p][3]:
            try:
                same = sha(real(p)) == old[p][3]
            except (OSError, TypeError):
                continue
            if same:
                db.execute("UPDATE files SET mtime=? WHERE id=?", (m, i))
                continue
        db.execute(
            "UPDATE files SET size=?,mtime=?,ocr=NULL,vec=NULL,error=NULL,taken=NULL,lat=NULL,lon=NULL,hash=NULL,ts=? WHERE id=?",
            (s, m, time.time(), i),
        )
        db.execute("DELETE FROM descs WHERE id=?", (i,))
lazy = [x for x in present if x.endswith("/")]
for p, (i, _, _, _, ms) in old.items():
    # Disk disconnected: keep the records.
    if not any((inside(p, r) for r in roots)):
        continue
    if any((inside(p, x) for x in broken)):
        continue
    gone = int(p not in present and (not any((p.startswith(x) for x in lazy))))
    if gone != ms:
        db.execute("UPDATE files SET missing=?,ts=? WHERE id=?", (gone, time.time(), i))
db.commit()
for n, (i, p) in enumerate(db.execute("SELECT id,path FROM files WHERE hash IS NULL AND missing=0").fetchall()):
    if p not in seen:
        continue
    try:
        db.execute("UPDATE files SET hash=? WHERE id=?", (sha(real(p)), i))
    except (OSError, TypeError):
        pass
    if n % 200 == 199:
        db.commit()
db.commit()
dup = 0
# Identical files: reuse finished data instead of computing it again.


def twins():
    global dup
    for i, h in db.execute("SELECT id,hash FROM files WHERE vec IS NULL AND error IS NULL AND missing=0 AND hash IS NOT NULL").fetchall():
        t = db.execute("SELECT id FROM files WHERE hash=? AND vec IS NOT NULL AND id<>? ORDER BY id LIMIT 1", (h, i)).fetchone()
        if t and os.path.exists(f"{THUMBS}/{t[0]}.jpg"):
            shutil.copyfile(f"{THUMBS}/{t[0]}.jpg", f"{THUMBS}/{i}.jpg")
            dup += 1
            db.execute(
                "UPDATE files SET (w,h,taken,lat,lon,ocr,vec)=(SELECT w,h,taken,lat,lon,ocr,vec FROM files WHERE id=?),ts=? WHERE id=?",
                (t[0], time.time(), i),
            )
    db.commit()


twins()
AV = "error IS NULL AND missing=0"
# First copies are processed, the others inherit the result.
FIRST = " AND NOT EXISTS(SELECT 1 FROM files g WHERE g.hash=files.hash AND g.id<files.id AND g.vec IS NULL AND g.error IS NULL AND g.missing=0)"
todo = [x for x in db.execute("SELECT id,path FROM files WHERE ocr IS NULL AND " + AV + FIRST).fetchall() if x[1] in seen]
for k in range(0, len(todo), 100):
    part = [(i, p) for i, p in todo[k : k + 100] if there(p)]
    if not part:
        continue
    rp = [real(p) for _, p in part]
    with tempfile.TemporaryDirectory(dir=DATA) as TMP:
        json.dump(rp, open(TMP + "/i", "w"))
        subprocess.run([DATA + "/ocr_exif", TMP + "/i", TMP + "/o", ",".join(OCR_LANGS)], check=True, stderr=subprocess.DEVNULL)
        R = json.load(open(TMP + "/o"))
    lost = {vid(p) for _, p in part if is_ext(p) and (not online(p, True))}
    for (i, p), r in zip(part, R):
        # Disk disconnected: come back later.
        if is_ext(p) and vid(p) in lost or (r.get("error") and (not there(p))):
            continue
        g = re.match("((?:19|20)\\d\\d):(\\d\\d):(\\d\\d)", r.get("taken", ""))
        tk = "-".join(g.groups()) if g and "01" <= g[2] <= "12" and ("01" <= g[3] <= "31") else None
        e = r.get("error")
        db.execute(
            "UPDATE files SET w=?,h=?,taken=?,lat=?,lon=?,ocr=?,t_ocr=?,error=?,ts=? WHERE id=?",
            (
                r.get("w"),
                r.get("h"),
                tk,
                r.get("lat"),
                r.get("lon"),
                r.get("ocr", None if e else ""),
                r.get("t_ocr"),
                e if e != "ocr" else None,
                time.time(),
                i,
            ),
        )
        if e == "ocr":
            db.execute("UPDATE files SET ocr='' WHERE id=?", (i,))
    db.commit()
t1 = time.time()
todo = [x for x in db.execute("SELECT id,path FROM files WHERE vec IS NULL AND " + AV + FIRST).fetchall() if x[1] in seen]
if todo:
    import torch
    from transformers import AutoModel, AutoProcessor

    m = AutoModel.from_pretrained(SIG, revision=SIG_REVISION, dtype=torch.float16).to("mps").eval()
    pr = AutoProcessor.from_pretrained(SIG, revision=SIG_REVISION)
    for n, (i, p) in enumerate(todo):
        t = time.time()
        try:
            if not online(p):
                continue
            im = open_image(real(p), 720)
            if not there(p):
                continue
            x = pr(images=im, return_tensors="pt")["pixel_values"].to("mps", torch.float16)
            with torch.no_grad():
                v = m.get_image_features(pixel_values=x)
            v = getattr(v, "pooler_output", v)[0].float().cpu()
            v = v / v.norm()
            assert torch.isfinite(v).all()
            im.thumbnail((400, 400))
            im.save(f"{THUMBS}/{i}.jpg", quality=80)
            db.execute("UPDATE files SET vec=?,t_vec=?,ts=? WHERE id=?", (v.numpy().tobytes(), time.time() - t, time.time(), i))
        except Exception as e:
            if there(p):
                db.execute("UPDATE files SET error=?,ts=? WHERE id=?", (type(e).__name__, time.time(), i))
        if n % 25 == 24:
            db.commit()
    db.commit()
twins()
q = lambda s: db.execute(s).fetchone()[0]
print(
    "files",
    q("SELECT count(*) FROM files WHERE missing=0"),
    "ok",
    q("SELECT count(*) FROM files WHERE vec IS NOT NULL AND missing=0"),
    "errors",
    dict(db.execute("SELECT error,count(*) FROM files WHERE error IS NOT NULL GROUP BY 1")),
    "dated",
    q("SELECT count(*) FROM files WHERE taken IS NOT NULL"),
    "gps",
    q("SELECT count(*) FROM files WHERE lat IS NOT NULL"),
    "text",
    q("SELECT count(*) FROM files WHERE length(ocr)>=3"),
    "copied",
    dup,
    "icloud skipped",
    cloud,
    "folders",
    len(roots),
    "unavailable",
    off,
    "new vec",
    len(todo),
    "ocr s",
    round(t1 - t0),
    "vec s",
    round(time.time() - t1),
    flush=True,
)
