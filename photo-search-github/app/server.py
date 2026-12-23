"""Search page. Listens on 127.0.0.1 only, keeps no request log, switches off after 30 minutes without an open page."""

import html, json, re, time, threading, subprocess, io, math, secrets, sys, datetime, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import numpy as np
from common import *

HITS = {}
ROOTS = []
VN = {}
TOKEN = secrets.token_urlsafe(24)
last = [time.time()]
L = threading.RLock()
docs = {}
since = [0.0, 0.0]
checked = [0.0]
txt = {"m": None, "state": "loading"}
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}


def place(p):
    if is_ext(p):
        return t("disk", name=VN.get(vid(p), T["unnamed"])) + "".join((" / " + x for x in os.path.dirname(p[6:]).split("/")[1:]))
    r = max((x for x in ROOTS if inside(p, x)), key=len, default=os.path.dirname(p))
    q = os.path.relpath(os.path.dirname(p), os.path.dirname(r))
    return q.replace("/", " / ")


def problem(p):
    """Why the original cannot be opened now; empty if everything is fine."""
    if not online(p, True):
        return t("orig_offline", name=VN.get(vid(p), T["unnamed"]))
    try:
        with open(real(p), "rb") as f:
            f.read(1)
        return ""
    except PermissionError:
        return T["orig_denied"]
    except (OSError, TypeError):
        return T["orig_missing"]


def lemset(s):
    o = set()
    for w in words(s):
        o |= lemmas(w)
    return o


def refresh(force=False):
    with L:
        if not force and time.time() - checked[0] < 5:
            return
        checked[0] = time.time()
        db = connect()
        for r in db.execute("SELECT id,path,w,h,taken,ocr,vec,missing,error,ts FROM files WHERE ts>?", (since[0],)).fetchall():
            i = r[0]
            since[0] = max(since[0], r[9])
            if r[7] or r[8] or r[6] is None:
                docs.pop(i, None)
                continue
            o = docs.get(i, {})
            docs[i] = {
                "id": i,
                "path": r[1],
                "w": r[2],
                "h": r[3],
                "taken": r[4],
                "ocr": r[5] or "",
                "vec": np.frombuffer(r[6], np.float32),
                "lo": lemset(r[5]),
                "d": o.get("d", ""),
                "k": o.get("k", []),
                "ld": o.get("ld", set()),
                "lk": o.get("lk", set()),
            }
        for i, d, k, ts in db.execute("SELECT id,description,keywords,ts FROM descs WHERE ts>? AND error IS NULL", (since[1],)).fetchall():
            if i in docs:
                k = json.loads(k or "[]")
                docs[i].update(d=d, k=k, ld=lemset(d), lk=lemset(" ".join(k)))
            since[1] = max(since[1], ts)
        live = {x[0] for x in db.execute("SELECT id FROM files WHERE missing=0")}
        ROOTS[:] = folders(db)
        VN.update(db.execute("SELECT id,name FROM volumes").fetchall())
        for i in [i for i in docs if i not in live]:
            docs.pop(i)
        db.close()


def load_text():
    try:
        import torch
        from transformers import AutoModel, AutoTokenizer

        torch.set_num_threads(4)
        m = AutoModel.from_pretrained(SIG, revision=SIG_REVISION, dtype=torch.float32).eval()
        m.vision_model = None
        txt["m"] = (m, AutoTokenizer.from_pretrained(SIG, revision=SIG_REVISION), torch)
        txt["state"] = "ready"
        embed(T["probe"])
    except Exception as e:
        txt["m"] = None
        txt["state"] = "error"
        print("text model", type(e).__name__, flush=True)


@functools.lru_cache(500)
def embed(q):
    m, tk, torch = txt["m"]
    with torch.no_grad():
        v = m.get_text_features(
            **{
                k: x
                for k, x in tk([q.lower()], padding="max_length", max_length=64, truncation=True, return_tensors="pt").items()
                if k == "input_ids"
            }
        )
    v = getattr(v, "pooler_output", v)[0].numpy()
    return v / np.linalg.norm(v)


def rank(q, mode="both"):
    """[(score, id, matched by words)]"""
    with L:
        D = list(docs.values())
    if not D:
        return []
    W = [w for w in words(q) if w not in STOP] or words(q)
    S = np.zeros(len(D))
    cov = np.zeros(len(D))
    if mode != "sem":
        for w in W:
            ls = query_lemmas(w)
            hit = np.zeros(len(D))
            for n, d in enumerate(D):
                s = 0
                if ls & d["lk"]:
                    s = 3
                elif ls & d["ld"]:
                    s = 2.4
                elif ls & d["lo"]:
                    s = 2 if len(w) > 2 else 1
                elif len(w) >= 4:
                    if any((x.startswith(w) for x in d["lk"])) or any((x.startswith(w) for x in d["ld"])):
                        s = 1.6
                    elif any((x.startswith(w) for x in d["lo"])):
                        s = 1.2
                hit[n] = s
            c = (hit > 0).sum()
            idf = math.log(1 + len(D) / (1 + c))
            S += hit * (0.4 + idf / 8)
            cov += hit > 0
        cov /= max(1, len(W))
        S = S / max(1, len(W)) * cov**2
    z = np.zeros(len(D))
    if mode != "lex" and txt["m"]:
        s = np.stack([d["vec"] for d in D]) @ embed(q)
        z = (s - s.mean()) / (s.std() + 1e-06)
    keep = (cov >= 0.99) | (cov >= 0.5) & (z > 1) | (z >= 2.2)
    tot = S + 0.6 * np.maximum(z, 0)
    return sorted(((float(tot[n]), D[n]["id"], bool(cov[n] > 0)) for n in np.flatnonzero(keep)), key=lambda x: (-x[0], x[1]))


def search(q, a, b, nodate, off, n=60):
    refresh()
    if words(q):
        R = rank(q)
    else:
        with L:
            R = [(0, d["id"], False) for d in sorted(docs.values(), key=lambda d: (d["taken"] or "", d["id"]), reverse=True)]
    hidden = 0
    out = []
    for s, i, l in R:
        d = docs.get(i)
        if not d:
            continue
        if a or b:
            if not d["taken"]:
                hidden += 1
                if not nodate:
                    continue
            elif a and d["taken"] < a or (b and d["taken"] > b):
                continue
        out.append({"id": i, "taken": d["taken"], "word": l, "alt": d["d"][:200]})
    return {"total": len(out), "undated": hidden, "items": out[off : off + n]}


def alive(pid):
    try:
        return "scan.py" in subprocess.run(["ps", "-p", str(int(pid)), "-o", "command="], capture_output=True, text=True).stdout
    except (TypeError, ValueError):
        return False


def progress():
    refresh()
    db = connect()
    q = lambda s: db.execute(s).fetchone()[0]
    o = {
        "folders": len(ROOTS),
        "hits": dict(HITS),
        "photos": q("SELECT count(*) FROM files WHERE missing=0"),
        "indexed": len(docs),
        "described": q("SELECT count(*) FROM descs d JOIN files f USING(id) WHERE d.error IS NULL AND f.missing=0"),
        "failed": q("SELECT count(*) FROM files WHERE missing=0 AND error IS NOT NULL")
        + q("SELECT count(*) FROM descs d JOIN files f USING(id) WHERE f.missing=0 AND d.error IS NOT NULL AND d.attempts>=3"),
        "undated": sum((not d["taken"] for d in list(docs.values()))),
        "semantic": txt["state"],
        "state": "stopped",
        "why": "",
        "sec": None,
    }
    db.close()
    try:
        s = json.load(open(STATUS))
    except (OSError, ValueError):
        s = {}
    if s:
        o.update(state=s["state"], why=s["why"], sec=s["sec"])
    if o["state"] in ("running", "paused", "index") and (not alive(s.get("pid"))):
        o["state"] = "stopped"
    return o


def page():
    s = open(APP + "/page.html", encoding="utf-8").read()
    v = {**T, "token": TOKEN, "lang": LANG}
    return re.sub("\\{\\{(\\w+)\\}\\}", lambda m: html.escape(v[m[1]]), s)


class Hd(BaseHTTPRequestHandler):

    def log_message(self, *a):
        pass

    def send(self, c, b, t="application/json; charset=utf-8", cache="no-store"):
        if not isinstance(b, bytes):
            b = json.dumps(b, ensure_ascii=False).encode()
        self.send_response(c)
        for k, v in {
            "Content-Type": t,
            "Content-Length": len(b),
            "Cache-Control": cache,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin",
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'none'; img-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        }.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(b)

    def go(self, f):
        last[0] = time.time()
        k = self.path.split("?")[0].strip("/").split("/")[0]
        HITS[k] = HITS.get(k, 0) + 1
        if self.headers.get("Host") not in HOSTS:
            return self.send(403, {"error": "host"})
        try:
            f()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (KeyError, ValueError):
            self.send(400, {"error": "bad request"})
        except FileNotFoundError:
            self.send(404, {"error": "not found"})
        except Exception as e:
            print("err", type(e).__name__, flush=True)
            self.send(500, {"error": "server"})

    def do_GET(self):
        self.go(self.get)

    def do_POST(self):
        self.go(self.post)

    def get(self):
        u = urllib.parse.urlsplit(self.path)
        Q = dict(urllib.parse.parse_qsl(u.query))
        P = u.path.strip("/").split("/")
        if u.path == "/":
            return self.send(200, page().encode(), "text/html; charset=utf-8")
        if u.path == "/strings.js":
            return self.send(
                200,
                (
                    "const LANG=" + json.dumps(LANG) + ",S=" + json.dumps({k[3:]: v for k, v in T.items() if k.startswith("js_")}, ensure_ascii=False)
                ).encode(),
                "text/javascript; charset=utf-8",
            )
        if u.path == "/app.js":
            return self.send(200, open(APP + "/app.js", "rb").read(), "text/javascript; charset=utf-8")
        if u.path == "/api/progress":
            return self.send(200, progress())
        if u.path == "/api/search":
            for k in ("from", "to"):
                if Q.get(k):
                    datetime.date.fromisoformat(Q[k])
            return self.send(200, search(Q.get("q", "")[:300], Q.get("from"), Q.get("to"), Q.get("nodate") == "1", max(0, int(Q.get("offset", 0)))))
        if len(P) == 2 and P[0] == "thumb":
            docs[int(P[1])]
            return self.send(200, open(f"{THUMBS}/{int(P[1])}.jpg", "rb").read(), "image/jpeg", "private, max-age=3600")
        if len(P) == 2 and P[0] == "view":
            p = docs[int(P[1])]["path"]
            try:
                b = io.BytesIO()
                open_image(real(p) if online(p, True) else "", 1600).save(b, "JPEG", quality=88)
                b = b.getvalue()
            except Exception:
                b = open(f"{THUMBS}/{int(P[1])}.jpg", "rb").read()
            return self.send(200, b, "image/jpeg")
        if len(P) == 3 and P[:2] == ["api", "photo"]:
            d = docs[int(P[2])]
            return self.send(
                200,
                {
                    "id": d["id"],
                    "name": os.path.basename(d["path"]),
                    "folder": place(d["path"]),
                    "problem": problem(d["path"]),
                    "taken": d["taken"],
                    "description": d["d"],
                    "keywords": d["k"],
                    "ocr": d["ocr"],
                },
            )
        self.send(404, {"error": "not found"})

    def post(self):
        if not secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN):
            return self.send(403, {"error": "token"})
        P = self.path.strip("/").split("/")
        if len(P) == 2 and P[0] in ("open", "reveal"):
            p = docs[int(P[1])]["path"]
            w = problem(p)
            if w:
                return self.send(409, {"error": w})
            p = real(p)
            subprocess.run(["open"] + (["-R"] if P[0] == "reveal" else []) + [p], check=True)
            return self.send(200, {"ok": True})
        self.send(404, {"error": "not found"})


def idle(s):
    while time.time() - last[0] < 1800:
        time.sleep(20)
    s.shutdown()


if __name__ == "__main__":
    os.umask(0o077)
    s = ThreadingHTTPServer(("127.0.0.1", PORT), Hd)
    s.daemon_threads = True
    refresh(True)
    threading.Thread(target=load_text, daemon=True).start()
    threading.Thread(target=idle, args=(s,), daemon=True).start()
    print("ready", flush=True)
    s.serve_forever()
