"""Creates the double-click files in the program folder, named in the chosen language."""

import os

from common import BASE, LANG
from i18n import STRINGS

FILES = {
    "launch_search": "open_search.py",
    "launch_add": "add_folder.py",
    "launch_scan": "start_scan.py",
    "launch_stop": "stop_scan.py",
    "launch_remove": "remove_folder.py",
}
for lang, s in STRINGS.items():
    for k, script in FILES.items():
        p = f"{BASE}/{s[k]}.command"
        if lang == LANG:
            with open(p, "w") as f:
                f.write(f'#!/bin/sh\ncd "$(dirname "$0")" && ./data/venv/bin/python app/{script}\n')
            os.chmod(p, 0o755)
        elif os.path.exists(p):
            os.remove(p)
