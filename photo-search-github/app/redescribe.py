"""Deletes all descriptions so that the next scan writes them again, for example after a change of language."""

import fcntl
import os

from common import DATA, LANG, connect
from i18n import NAMES, STRINGS

T = STRINGS[LANG]
lock = open(DATA + "/logs/scan.lock", "w")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    raise SystemExit(T["redo_busy"])
db = connect()
n = db.execute("SELECT count(*) FROM descs").fetchone()[0]
if input(T["redo_ask"].format(n=n, lang=NAMES[LANG])).strip().lower() != T["redo_yes"]:
    raise SystemExit(T["cancelled"])
db.execute("DELETE FROM descs")
db.commit()
print(T["redo_done"])
