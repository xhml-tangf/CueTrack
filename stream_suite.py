# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Fixed, causal, bilingual experiment. Audio never enters the aligner."""
from pathlib import Path
from time import perf_counter, sleep
import argparse
from dataclasses import asdict
import hashlib
import json
import re
import numpy as np
from rapidfuzz.distance import Levenshtein
from scenarios import RATE, clip, speech_bounds
from tracker import Tracker, units
from stream_data import FIX, SOURCES

OUT=Path("results/stream/runs")
def suite(lang, *, extra_ids=None):
    if lang=="zh":
        refs={s["id"]:s["text"] for s in json.loads(Path("fixtures/aishell/manifest.json").read_text(encoding="utf8"))}
        keys=[0,1,2,3,4,5,4500,4501,4502,4503,4504,4505]
        load=clip
    else:
        refs={int(k):v for k,v in json.loads((FIX/f"{lang}.json").read_text()).items()}
        keys=SOURCES[lang][3] if extra_ids is None else extra_ids
        if extra_ids is not None:
            refs={k:re.sub(r"\[[a-z]+\]|\([a-z]+\)|<unk>", "", s) for k,s in refs.items()}
        load=lambda k:np.load(FIX/f"{lang}{k}.npy")
    # Last three utterances in each monolingual set are not in the script.
    script=[refs[k] for k in keys[:9]]
    order=[0,1,9,2,3,10,7,8,11,4,5] if lang!="mix" else list(range(len(keys)))
    segments=[np.zeros(4000,np.float32)]
    truth=[]
    for j in order:
        src=keys[j]
        y=load(src)
        y=y[:len(y)//160*160]
        on,off=speech_bounds(y)
        lo=max(0,round((on-.12)*RATE))
        hi=round((off+.12)*RATE)
        start=sum(map(len,segments))/RATE
        truth.append(dict(index=j if j<len(script) else -1,source=src,ref=refs[src],
                          onset=float(start+on-lo/RATE),stop=float(start+off-lo/RATE)))
        y=y[lo:hi]
        segments.extend([(.85*y/np.max(np.abs(y))).astype(np.float32),np.zeros(2560,np.float32)])
    segments.append(np.zeros(RATE,np.float32))
    return script,truth,np.concatenate(segments)

def words(text):
    return re.findall(r"[\u3400-\u9fff]|[a-z]+(?:'[a-z]+)?|[0-9]",text.lower().replace("’","'"))

def score(data):
    events=data["events"]
    rows=data["rows"]
    results=[]
    wrong=offscript=0
    for i,event in enumerate(events):
        t=event["onset"]
        until=min(event["stop"]+.5, events[i+1]["onset"] if i+1<len(events) else data["duration"]+.5)
        moves=[r for r in rows if t<=r["audio"] and r["at"]<=until and r["advanced"]]
        index=event["index"]
        if index<0:
            offscript+=sum(r["audio"]>=t+.4 for r in moves)
            continue
        wrong+=sum(r["audio"]>=t+.45 and r["line"]!=index for r in moves)
        valid=[r for r in moves if r["line"]==index and r["offset"]>=2]
        recovery=None
        if i and events[i-1]["index"]<0:
            prev=events[i-2]["index"]
            recovery="resume" if prev+1==index else "back" if prev>index else "skip"
        ready=None
        if i and not recovery and events[i-1]["index"]+1==index:
            pre=[r for r in rows if r["at"]<t]
            ready=bool(pre and index in (pre[-1]["prompt_line"],pre[-1]["peek_line"]))
        results.append(dict(line=index,recovery=recovery,ready=ready,
                            near_end=any(r["offset"]>=len(units(event["ref"]))-1 for r in valid),
                            ms=round((valid[0]["at"]-t)*1000) if valid else None))
    ref=words(" ".join(e["ref"] for e in events))
    hyp=words(data["text"] or "")
    vals=[r["ms"] for r in results if r["ms"] is not None]
    return dict(steps=len(rows), units=len(ref), edits=Levenshtein.distance(ref,hyp) if data["text"] is not None else None,
                located=len(vals), total=len(results),end=sum(r["near_end"] for r in results),
                preview=sum(r["ready"] is True for r in results),transitions=sum(r["ready"] is not None for r in results),
                median=round(np.median(vals)) if vals else None,p95=round(np.percentile(vals,95)) if vals else None,
                wrong=wrong,offscript=offscript,recovery={r["recovery"]:r["ms"] for r in results if r["recovery"]},
                checks=results)

class Trial:
    def __init__(self,script,samples,fast):
        self.tracker=Tracker(script)
        self.samples=samples
        self.fast=fast
        self.rows=[]
        self.start=perf_counter()
        self.elapsed=self.clock=0.
    def read(self,a,b):
        self.clock=min(b,len(self.samples))/RATE
        if not self.fast:
            sleep(max(0,self.clock+self.start-perf_counter()))
        self.elapsed=max(self.elapsed,self.clock)
        self.begin=perf_counter()
        x=self.samples[a:b]
        return np.pad(x,(0,b-a-len(x))) if len(x)<b-a else x
    def emit(self,text):
        now=perf_counter()
        at=self.elapsed+now-self.begin if self.fast else now-self.start
        p=self.tracker.feed(text,at)
        end=perf_counter()
        self.elapsed=at+end-now
        self.rows.append(dict(audio=self.clock,at=self.elapsed,ms=round((end-self.begin)*1000,2),
                              tail=text[-60:],**asdict(p)))
        self.begin=end

def run(model,name,langs,fast=False):
    OUT.mkdir(parents=True,exist_ok=True)
    for lang in langs:
        script,events,audio=suite(lang)
        model(Trial(script,audio[:RATE*2],True),lang)
        trial=Trial(script,audio,fast)
        text=model(trial,lang)
        data=dict(model=name,lang=lang,script=script,events=events,text=text,rows=trial.rows,
                  duration=len(audio)/RATE,wall=perf_counter()-trial.start,fast=fast,
                  sha=hashlib.sha256(audio).hexdigest())
        data["summary"]=score(data)
        print(lang, {k:v for k,v in data["summary"].items() if k!="checks"},(text or "")[:80],flush=True)
        tag="-fast" if fast else ""
        (OUT/f"{name}-{lang}{tag}.json").write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding="utf8")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("name",choices=("zip","r2","r2u1","r2320","nv","nv80","nvzh","x2","x2320"))
    parser.add_argument("--langs",nargs="+",default=["zh","en","mix"])
    parser.add_argument("--fast",action="store_true")
    args=parser.parse_args()
    import torch
    torch.set_num_threads(3)
    print(torch.cuda.get_device_name(),flush=True)
    with torch.inference_mode():
        if args.name=="zip":
            from stream_zip import Zip
            model=Zip()
        elif args.name.startswith("r2"):
            from stream_r2 import R2
            model=R2(int(args.name=="r2u1"),5120 if args.name=="r2320" else 2560)
        elif args.name.startswith("nv"):
            from stream_nv import NV
            model=NV(0 if args.name=="nv80" else 3,"zh-CN" if args.name=="nvzh" else "auto")
        elif args.name.startswith("x2"):
            from stream_x2 import X2
            model=X2(4 if args.name=="x2320" else 1)
        run(model,args.name,args.langs,args.fast)
