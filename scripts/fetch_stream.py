# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Download pinned streaming checkpoints with resumable range requests."""
import concurrent.futures as cf
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

SOURCES = {
    "zip": ("csukuangfj/sherpa-onnx-streaming-zipformer-bilingual-zh-en-2023-02-20","98590b7ed6443e77b714204da2757d75e1a642f4"),
    "nv": ("nvidia/nemotron-3.5-asr-streaming-0.6b","ea30d66debe3740a08b573244286791d423d6b3e"),
    "r2": ("netease-youdao/Confucius4-R2T2-GGUF","86ff0251cb9f456b63aeef5f80137f104e22869a"),
    "processor": ("netease-youdao/Confucius4-R2T2","d07b4a593610c16074cfc941fba052a7a12eeda3"),
    "x2": ("x-square-robot/X2Streaming-ASR-4B-1009","4c8df16b8d7f8b50c95590c4d7907436ebe4aa08")
}
def download(name):
    repo,revision=SOURCES["r2" if name=="r2q4" else name]
    root=Path("models")/("r2" if name=="processor" else name)
    root.mkdir(exist_ok=True,parents=True)
    url=f"https://huggingface.co/{repo}/resolve/{revision}/"
    meta=root/f"index-{name}.txt"
    if name=="r2q4" and Path("models/r2/index-hf.txt").exists():
        meta=Path("models/r2/index-hf.txt")
    if not meta.exists():
        raw=subprocess.check_output(["curl","-fsSL","--connect-timeout","12","--max-time","60","--retry","6","--retry-all-errors",f"https://huggingface.co/api/models/{repo}/revision/{revision}?blobs=true"])
        meta.write_bytes(raw)
    info=json.loads(meta.read_bytes())
    assert info["sha"]==revision
    for f in sorted(info["siblings"],key=lambda f:f["size"]):
        key=f["rfilename"]
        if name=="processor" and not key.endswith((".txt",".json")):
            continue
        if name=="r2q4" and not key.endswith("Q4_K_M.gguf"):continue
        if not (name=="r2q4" or key.endswith((".json",".safetensors","Q8_0.gguf")) and name!="zip" and not (name=="nv" and key.endswith(".gguf"))
                or name=="processor" and key=="merges.txt"
                or name=="zip" and (key=="tokens.txt" or key.startswith(("encoder-","decoder-","joiner-")) and ".int8." not in key)):
            continue
        path=root/key
        size=f["size"]
        sha=f.get("lfs",{}).get("sha256")
        def good():
            if not path.is_file() or path.stat().st_size!=size:return False
            with path.open("rb") as h:
                return not sha or hashlib.file_digest(h,"sha256").hexdigest()==sha
        if good(): continue
        block=8*1024*1024
        def job(start):
            end=min(start+block,size)-1
            part=path.with_name(key+f".{start}.tmp")
            if part.exists() and part.stat().st_size==end+1-start:return part
            for n in range(16):
                cmd=["curl","-fsL","--connect-timeout","10","--max-time","150","-o",str(part)]
                if size>block:cmd+=["--range",f"{start}-{end}"]
                result=subprocess.run(cmd+[url+key+f"?download=true&part={start}&attempt={n}"])
                if result.returncode==0 and part.stat().st_size==end+1-start:return part
                time.sleep(n+1)
            raise RuntimeError((key,start))
        with cf.ThreadPoolExecutor(12) as pool:
            parts=[pool.submit(job,i) for i in range(0,size,block)]
            for i,p in enumerate(cf.as_completed(parts),1):
                p.result()
                if i%20==0:print(name,key,i,len(parts),flush=True)
            with path.open("wb") as h:
                for p in parts:h.write(p.result().read_bytes())
            if not good():raise ValueError(path)
            for p in parts:p.result().unlink()
            print(name,key,size,flush=True)
    (root/("processor-revision.txt" if name=="processor" else "revision.txt")).write_text(revision)
    if name=="r2":download("processor")
    if name=="r2q4":
        import shutil
        src=Path("models/r2/mmproj-Confucius4-R2T2-Q8_0.gguf")
        target=root/src.name
        if not target.exists():shutil.copyfile(src,target)
        assert hashlib.sha256(target.read_bytes()).hexdigest()==next(
            f["lfs"]["sha256"] for f in info["siblings"] if f["rfilename"]==src.name)
if __name__=="__main__":
    for n in sys.argv[1:]:
        try:download(n)
        except Exception as exc:
            print(n,"error",repr(exc),flush=True)
            raise
