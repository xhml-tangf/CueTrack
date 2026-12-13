# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Download a small, fixed AISHELL-1 test subset. Never sends local audio."""
import json
import time
import urllib.request
from pathlib import Path

BASE = "https://datasets-server.huggingface.co/rows?dataset=knoveleng%2Faishell1-mandarin&config=default&split=test"
OUT = Path(__file__).resolve().parents[1] / "fixtures" / "aishell"

def get(url):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=25) as response:
                return response.read()
        except OSError as error:
            if attempt == 3:
                raise
            print(type(error).__name__, "retry", flush=True)
            time.sleep(2)

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for offset in (0, 2000, 4500, 1000, 3100, 6100):
        if all((OUT/f"{i}.audio").exists() for i in range(offset, offset+6)) and (OUT/"manifest.json").exists():
            cached = json.loads((OUT/"manifest.json").read_text(encoding="utf8"))
            subset = [item for item in cached if offset <= item["id"] < offset+6]
            if len(subset) == 6:
                manifest.extend(subset)
                continue
        rows = json.loads(get(f"{BASE}&offset={offset}&length=6"))["rows"]
        for item in rows:
            row = item["row"]
            index = item["row_idx"]
            path = OUT / f"{index}.audio"
            if not path.exists():
                source = row["audio"][0]["src"]
                if not source.startswith("https://"):
                    raise ValueError("Expected HTTPS audio")
                path.write_bytes(get(source))
            manifest.append(dict(id=index, text=row["text"], duration=row["duration"]))
            print(index, path.stat().st_size, round(row["duration"],2), flush=True)
    (OUT/"manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf8")

if __name__ == "__main__":
    main()
