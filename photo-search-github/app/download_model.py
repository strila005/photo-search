"""Downloads the SigLIP 2 model once, during installation. Later the program works offline."""

import os

os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
from huggingface_hub import snapshot_download

from settings import DATA, SIG, SIG_REVISION

snapshot_download(SIG, revision=SIG_REVISION, cache_dir=DATA + "/hf/hub", allow_patterns=["*.json", "*.model", "*.safetensors"])
