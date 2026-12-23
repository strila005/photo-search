"""Stops the scan; finished descriptions stay."""

import json, os, signal, subprocess, time
from common import STATUS, T

try:
    pid = json.load(open(STATUS))["pid"]
except (OSError, ValueError):
    pid = 0
c = lambda: pid and "/scan.py" in subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
if not c():
    print(T["scan_not_running"])
else:
    os.kill(pid, signal.SIGTERM)
    for _ in range(40):
        if not c():
            break
        time.sleep(0.5)
    print(T["scan_stopping"] if c() else T["scan_stopped"])
