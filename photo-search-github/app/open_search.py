"""Starts the search page if needed and opens it in the browser."""

import os, subprocess, time, sys
from common import APP, DATA, PORT, T, open_local, t

U = f"http://127.0.0.1:{PORT}/"


def up():
    try:
        return b"photo" in open_local(U + "api/progress", timeout=20).read()
    except OSError:
        return False


if not up():
    subprocess.Popen(
        [sys.executable, APP + "/server.py"],
        stdin=subprocess.DEVNULL,
        stdout=open(DATA + "/logs/server.log", "w"),
        stderr=subprocess.STDOUT,
        start_new_session=True,
        cwd=APP,
    )
    for _ in range(90):
        time.sleep(1)
        if up():
            break
    else:
        sys.exit(T["search_failed"])
if "--no-open" not in sys.argv:
    subprocess.run(["open", U])
print(t("search_open", url=U))
