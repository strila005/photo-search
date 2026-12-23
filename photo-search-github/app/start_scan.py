"""Starts the scan in the background."""

import subprocess, sys
from common import APP, DATA, T

if "Battery Power" in subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout:
    print(T["on_battery"])
subprocess.Popen(
    ["/usr/bin/nice", "-n", "10", sys.executable, APP + "/scan.py"],
    stdin=subprocess.DEVNULL,
    stdout=open(DATA + "/logs/scan.log", "a"),
    stderr=subprocess.STDOUT,
    start_new_session=True,
    cwd=APP,
)
print(T["scan_started"])
