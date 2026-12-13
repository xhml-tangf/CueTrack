# SPDX-License-Identifier: AGPL-3.0-only
"""Immutable official GGUFs, resumable downloads and atomic, verified install."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import file_digest
from pathlib import Path
from http.client import HTTPException
import os
import time
from urllib.request import Request, urlopen

BASE = ("https://huggingface.co/netease-youdao/Confucius4-R2T2-GGUF/resolve/"
        "86ff0251cb9f456b63aeef5f80137f104e22869a/")
FILES = (
    ("mmproj-Confucius4-R2T2-Q8_0.gguf", 348336544,
     "8dc2c67e6a0484114928142d098db7ad94ae9f34c78948ef9d37a9678418cb65"),
    ("Confucius4-R2T2-Q8_0.gguf", 1834422208,
     "151097e43957a19984ea7de66e8144ce69b95039eb31c93da4f58db367e455c3"),
)
BLOCK = 8 * 1024**2
TOTAL = sum(size for _, size, _ in FILES)
DATA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "CueTrack"
MODELS = DATA / "models" / "r2-q8"


def verified(path, size, sha):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest() == sha


def part(url, path, start, size):
    end = min(start + BLOCK, size) - 1
    count = end - start + 1
    if path.is_file() and path.stat().st_size == count:
        return count
    for attempt in range(6):
        try:
            req = Request(f"{url}?download=true&part={start}&attempt={attempt}",
                          headers={"Range": f"bytes={start}-{end}"})
            with urlopen(req, timeout=40) as response:
                if response.headers.get("Content-Range") != f"bytes {start}-{end}/{size}":
                    raise IOError("服务器未返回所需的数据范围")
                block = response.read(count + 1)
                if len(block) != count:
                    raise IOError("下载不完整")
            break
        except (OSError, EOFError, ValueError, HTTPException) as exc:
            if attempt == 5:
                raise IOError(f"无法连接 Hugging Face，请检查网络后重试。{exc}") from exc
            time.sleep(1 + attempt)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(block)
    temp.replace(path)
    return count


def prepare(report, directory=MODELS):
    directory.mkdir(parents=True, exist_ok=True)
    done = 0
    for name, size, sha in FILES:
        target = directory / name
        report("校验本地模型", done)
        if verified(target, size, sha):
            done += size
            continue
        pieces = [(i, directory / f"{name}.{i}.part") for i in range(0, size, BLOCK)]
        report("下载语音模型", done)
        with ThreadPoolExecutor(6) as pool:
            jobs = [pool.submit(part, BASE + name, path, i, size) for i, path in pieces]
            try:
                for job in as_completed(jobs):
                    done += job.result()
                    report("下载语音模型", done)
            finally:
                for job in jobs:
                    job.cancel()
        report("合并与校验", done)
        partial = target.with_suffix(".new")
        with partial.open("wb") as out:
            for _, path in pieces:
                out.write(path.read_bytes())
        if not verified(partial, size, sha):
            partial.unlink()
            for _, path in pieces:
                path.unlink()
            raise IOError("模型校验未通过，请重试下载。")
        partial.replace(target)
        for _, path in pieces:
            path.unlink()
    report("模型已就绪", done)


if __name__ == "__main__":
    import json
    import sys
    try:
        prepare(lambda stage, n: print(json.dumps([stage, n]), flush=True))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
