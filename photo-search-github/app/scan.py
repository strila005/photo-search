"""Full scan: updates the index, then describes every photo with the local model. Each photo is saved at once."""

import sys, io, json, time, base64, sqlite3, urllib.request, subprocess, shutil, signal, fcntl, re, statistics as st
from common import *
from i18n import PROMPT

SCHEMA = {
    "type": "object",
    "properties": {"description": {"type": "string"}, "keywords": {"type": "array", "items": {"type": "string"}, "minItems": 8, "maxItems": 15}},
    "required": ["description", "keywords"],
}
os.umask(0o077)
lock = open(DATA + "/logs/scan.lock", "w")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    print("already running")
    sys.exit(0)
API = f"http://127.0.0.1:{OLLAMA_PORT}"
srv = None
recent = []


def status(state, why=""):
    tmp = STATUS + ".tmp"
    json.dump({"state": state, "why": why, "pid": os.getpid(), "ts": time.time(), "sec": st.median(recent[-30:]) if recent else None}, open(tmp, "w"))
    os.replace(tmp, STATUS)


def stop_model():
    global srv
    if srv:
        srv.terminate()
        try:
            srv.wait(15)
        except subprocess.TimeoutExpired:
            srv.kill()
        srv = None


def start_model():
    global srv
    # The proxy settings keep the model server from reaching the internet.
    stop_model()
    env = {
        **os.environ,
        "OLLAMA_HOST": f"127.0.0.1:{OLLAMA_PORT}",
        "OLLAMA_MODELS": DATA + "/models",
        "OLLAMA_NO_CLOUD": "1",
        "OLLAMA_MAX_LOADED_MODELS": "1",
        "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_NOPRUNE": "1",
        "HTTPS_PROXY": "http://127.0.0.1:9",
        "HTTP_PROXY": "http://127.0.0.1:9",
        "NO_PROXY": "127.0.0.1,localhost",
    }
    srv = subprocess.Popen([DATA + "/ollama/ollama", "serve"], env=env, stdout=open(DATA + "/logs/ollama.log", "w"), stderr=subprocess.STDOUT)
    for _ in range(120):
        if srv.poll() is not None:
            raise RuntimeError(T["err_port"])
        try:
            open_local(API + "/api/version", timeout=2)
            return
        except OSError:
            time.sleep(1)
    raise RuntimeError(T["err_silent"])


caf = None


def awake(on):
    """Keeps the Mac awake only while the scan is really working."""
    global caf
    if on and (not caf or caf.poll() is not None):
        caf = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
    if not on and caf:
        caf.terminate()
        caf.wait()
        caf = None


def refresh_index():
    awake(True)
    stop_model()
    status("index")
    for k in range(3):
        if subprocess.run([sys.executable, APP + "/index.py"]).returncode == 0:
            return
        time.sleep(5)
    raise RuntimeError(T["err_index"])


def bye(*_):
    raise SystemExit(0)


signal.signal(signal.SIGTERM, bye)
signal.signal(signal.SIGINT, bye)


def blocked():
    if shutil.disk_usage(DATA).free < MIN_FREE_GB * 1e9:
        return t("why_space", n=f"{MIN_FREE_GB:g}")
    if (
        os.environ.get("PHOTO_SCAN_ON_BATTERY") != "1"
        and "Battery Power" in subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
    ):
        return T["why_battery"]


class BadImage(Exception):
    pass


class Gone(Exception):
    pass


def describe(p, seed=1):
    try:
        b = io.BytesIO()
        open_image(real(p), 720).save(b, "JPEG", quality=90)
    except Exception as x:
        raise Gone() if not there(p) else BadImage(type(x).__name__)
    if is_ext(p) and (not there(p)):
        raise Gone()
    q = {
        "model": MODEL,
        "stream": False,
        "format": SCHEMA,
        "keep_alive": "10m",
        "options": {"temperature": 0.1 + 0.2 * (seed - 1), "num_ctx": 2048, "num_predict": 450, "repeat_penalty": 1.1, "seed": seed},
        "messages": [{"role": "user", "content": PROMPT[LANG], "images": [base64.b64encode(b.getvalue()).decode()]}],
    }
    r = json.load(open_local(urllib.request.Request(API + "/api/chat", json.dumps(q).encode(), {"Content-Type": "application/json"}), timeout=300))
    j = json.loads(r["message"]["content"])
    return (j["description"].strip(), list(dict.fromkeys((x.strip().lower() for x in j["keywords"] if x.strip()))))


state, why = ("stopped", "")
try:
    db = connect()
    fails = 0
    known = None
    while True:
        F = folders(db)
        now = {f for f in F if online(f)}
        all_ = set(F)
        # New folder, or a disk came back.
        if known is None or all_ != known[0] or now - known[1]:
            refresh_index()
            db.execute("DROP TABLE IF EXISTS temp.skipi")
        known = (all_, now)
        off = [f for f in F if f not in now]
        db.execute("CREATE TEMP TABLE IF NOT EXISTS offv(id TEXT PRIMARY KEY)")
        db.execute("DELETE FROM offv")
        db.execute("CREATE TEMP TABLE IF NOT EXISTS skipi(id INTEGER PRIMARY KEY)")
        db.executemany("INSERT OR IGNORE INTO offv VALUES(?)", [(vid(f),) for f in off if is_ext(f)])
        db.commit()
        r = db.execute(
            """SELECT f.id,f.path,coalesce(d.attempts,0) FROM files f LEFT JOIN descs d ON d.id=f.id WHERE f.missing=0 AND f.error IS NULL AND f.id NOT IN (SELECT id FROM skipi) AND NOT EXISTS(SELECT 1 FROM offv v WHERE f.path LIKE 'vol://'||v.id||'/%')
            AND (d.id IS NULL OR (d.error IS NOT NULL AND d.attempts<3)) ORDER BY coalesce(d.attempts,0),f.id LIMIT 1"""
        ).fetchone()
        if not r:
            wait = [f for f in off if is_ext(f)]
            if not wait:
                state = "done"
                break
            left = db.execute(
                "SELECT count(*) FROM files f LEFT JOIN descs d ON d.id=f.id WHERE f.missing=0 AND f.error IS NULL AND (d.id IS NULL OR (d.error IS NOT NULL AND d.attempts<3))"
            ).fetchone()[0]
            # Everything is described, the disk is not needed.
            if not left:
                state = "done"
                break
            stop_model()
            awake(False)
            status("paused", t("why_disk", names=", ".join(sorted({volname(db, f) for f in wait})), n=left))
            time.sleep(5)
            continue
        tw = db.execute(
            "SELECT d.model,d.description,d.keywords FROM files a JOIN files b ON b.hash=a.hash AND b.id<>a.id JOIN descs d ON d.id=b.id WHERE a.id=? AND d.error IS NULL LIMIT 1",
            (r[0],),
        ).fetchone()
        if tw:
            db.execute("INSERT OR REPLACE INTO descs SELECT id,?,?,?,0,NULL,1,? FROM files WHERE id=?", (*tw, time.time(), r[0]))
            db.commit()
            continue
        w = blocked()
        if w:
            stop_model()
            awake(False)
            while w := blocked():
                status("paused", w)
                time.sleep(30)
        if not srv or srv.poll() is not None:
            start_model()
        awake(True)
        status("running")
        t0 = time.time()
        d = k = e = None
        i, p, a = r
        try:
            d, k = describe(p, a + 1)
            fails = 0
        except Gone:
            # The disk is there but the file is not: leave it alone.
            if is_ext(p) and online(p, True) and (not there(p)):
                db.execute("INSERT OR IGNORE INTO skipi VALUES(?)", (i,))
                db.commit()
            elif not is_ext(p):
                db.execute("UPDATE files SET missing=1,ts=? WHERE id=?", (time.time(), i))
                db.commit()
            continue
        except BadImage as x:
            e = "Image:" + str(x)
        except urllib.error.HTTPError as x:
            e = f"HTTP{x.code}"
            fails += 1
        except (OSError, TimeoutError) as x:
            e = type(x).__name__
            fails += 1
            stop_model()
        except Exception as x:
            e = type(x).__name__
        dt = time.time() - t0
        if not db.execute("SELECT 1 FROM files WHERE id=?", (i,)).fetchone():
            continue
        db.execute(
            """INSERT INTO descs VALUES(?,?,?,?,?,?,1,?) ON CONFLICT(id) DO UPDATE SET model=excluded.model,description=excluded.description,keywords=excluded.keywords,
            t=excluded.t,error=excluded.error,attempts=attempts+1,ts=excluded.ts""",
            (i, MODEL, d, json.dumps(k, ensure_ascii=False) if k else None, dt, e, time.time()),
        )
        db.commit()
        if not e:
            recent.append(dt)
        if fails >= 8:
            raise RuntimeError(T["err_model"])
except SystemExit:
    pass
except Exception as x:
    state, why = ("error", str(x)[:200] if isinstance(x, RuntimeError) else type(x).__name__)
finally:
    stop_model()
    awake(False)
    status(state, why)
