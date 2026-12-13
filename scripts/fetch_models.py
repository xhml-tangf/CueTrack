# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""One-time model setup. The benchmark itself only opens cached weights."""
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "120")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
from faster_whisper.utils import download_model

REVISIONS = {
    "base": "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66",
    "small": "536b0662742c02347bc0e980a01041f333bce120",
    "large-v3-turbo": "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
}

if __name__ == "__main__":
    for name in sys.argv[1:] or ["base", "small", "large-v3-turbo"]:
        if name not in REVISIONS:
            raise ValueError(f"Unknown benchmark model: {name}")
        directory = Path(__file__).resolve().parents[1] / "models" / name
        if (directory/"model.bin").is_file() and (directory/"revision.txt").is_file():
            if (directory/"revision.txt").read_text().strip() == REVISIONS[name]:
                print(f"Cached {name}")
                continue
        print(f"Fetching {name}", flush=True)
        path = download_model(name, output_dir=str(directory), revision=REVISIONS[name])
        (directory / "revision.txt").write_text(REVISIONS[name], encoding="ascii")
        print(f"{name}: {path}", flush=True)
