# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Small bilingual smoke suite. Original clips remain local."""
from pathlib import Path
import json, subprocess, concurrent.futures as cf
import numpy as np

FIX=Path("fixtures/stream")
SOURCES={
    "en":("hf-internal-testing/librispeech_asr_dummy","clean","validation",[19,21,22,23,35,40,44,47,48,61,64,72]),
    "mix":("AudioLLMs/seame_dev_sge","seame_dev_sge","test",[9,10,33,34,43,52,61,0]),
}
def download():
    import av
    def fetch(url,path):
        subprocess.run(["curl","-fsSL","--retry","4","--retry-all-errors","--max-time","55","-o",str(path),url],check=True)
    FIX.mkdir(exist_ok=True,parents=True)
    for lang,(repo,config,split,ids) in SOURCES.items():
        meta=Path("results/stream")/(repo.split("/")[-1]+".json")
        meta.parent.mkdir(exist_ok=True,parents=True)
        if not meta.exists():
            fetch(f"https://datasets-server.huggingface.co/rows?dataset={repo}&config={config}&split={split}&offset=0&length=80",meta)
        rows=json.loads(meta.read_text(encoding="utf8"))["rows"]
        def one(i):
            item=rows[i]["row"]
            wav=FIX/f"{lang}{i}.npy"
            if not wav.exists():
                temp=wav.with_suffix(".audio")
                fetch((item.get("context") or item.get("audio"))[0]["src"],temp)
                with av.open(str(temp)) as audio:
                    sr=av.AudioResampler(format="flt",layout="mono",rate=16000)
                    frames=[y.to_ndarray().ravel() for x in audio.decode(audio=0) for y in sr.resample(x)]
                    frames.extend(y.to_ndarray().ravel() for y in sr.resample(None))
                    np.save(wav,np.concatenate(frames))
            label=(item.get("answer") or item["text"]).replace("(em)","").replace("*","")
            print(lang,i,len(np.load(wav))/16000,flush=True)
            return (i,label)
        with cf.ThreadPoolExecutor(4) as pool:
            (FIX/(lang+".json")).write_text(json.dumps(dict(pool.map(one,ids))),encoding="utf8")
if __name__=="__main__":
    download()
