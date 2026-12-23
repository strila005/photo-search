"""Paths and settings. Settings live in data/config.json; anything missing there gets its default value here."""

import json
import os
import sys

from i18n import NAMES, OCR

APP = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(APP)
DATA = os.environ.get("PHOTO_SEARCH_DATA") or BASE + "/data"
CONFIG = DATA + "/config.json"
try:
    with open(CONFIG, encoding="utf-8") as _f:
        _c = json.load(_f)
except FileNotFoundError:
    _c = {}
LANG = _c.get("language", "en")
if LANG not in NAMES:
    sys.exit(f"data/config.json: language must be one of {', '.join(NAMES)}")
OCR_LANGS = _c.get("ocr_languages") or OCR[LANG]
MODEL = _c.get("model", "gemma3:4b")
if "cloud" in MODEL:
    sys.exit("data/config.json: cloud models are not allowed, photos must stay on this computer")
PORT = int(_c.get("port", 8766))
OLLAMA_PORT = int(_c.get("ollama_port", 11436))
MIN_FREE_GB = float(_c.get("min_free_gb", 10))
SIG = "google/siglip2-base-patch16-224"
SIG_REVISION = "75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2"
THUMBS = DATA + "/thumbs"
STATUS = DATA + "/scan_status.json"


def save(**changes):
    os.makedirs(DATA, exist_ok=True)
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump({**_c, **changes}, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":  # used by install.sh: settings.py language <code> | settings.py get <NAME>
    if sys.argv[1] == "language":
        if sys.argv[2] not in NAMES:
            sys.exit(f"Language must be one of: {', '.join(NAMES)}")
        save(language=sys.argv[2])
    else:
        print(globals()[sys.argv[2]])
