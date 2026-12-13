# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Real-time R2T2 and optional CUDA Small in separate processes with one clock."""
from dataclasses import asdict
import argparse
import hashlib
import json
import multiprocessing as mp
from queue import Empty
from time import perf_counter as now, sleep
import subprocess
from threading import Event,Thread
import traceback

import numpy as np
from benchmarks.paired_cases import CASES, ROOT, scenario, RATE
from benchmarks.stream_suite import Trial, score
from cuetrack.alignment.tracker import Tracker


class PrimaryInput:
    def __init__(self, samples, start, queue):
        self.samples,self.start,self.queue=samples,start,queue
        self.resets=[]

    def read(self,a,b):
        self.audio=min(len(self.samples),b)/RATE
        sleep(max(0,self.start+self.audio-now()))
        x=self.samples[a:b]
        if len(x)<b-a:x=np.pad(x,(0,b-a-len(x)))
        self.begin=now()
        return x

    def emit(self,text):
        self.queue.put(("r2",self.audio,self.begin,now(),text))


def worker(name, pipe, queue, mode, quant="q8"):
    try:
        if name=="r2":
            import torch
            torch.set_num_threads(3)
            from cuetrack.asr.stream_r2 import R2
            model=R2(0,5120,quant)
        else:
            from experiments.recognize import Whisper
            model=Whisper("small").model
        while True:
            job=pipe.recv()
            if job is None:break
            samples,lang,context=job
            def infer(buf):
                segments,_=model.transcribe(buf,language="en" if lang=="en" else "zh",
                    beam_size=1, temperature=0, condition_on_previous_text=False,
                    without_timestamps=True,max_new_tokens=80,vad_filter=False)
                return "".join(s.text for s in segments)
            if name=="r2":
                with torch.inference_mode():
                    model(Trial(["warmup"],samples[:2*RATE],True),lang)
            else:
                infer(samples[:2*RATE])
            queue.put(("ready",name))
            start=pipe.recv()
            if name=="r2":
                with torch.inference_mode():
                    source=PrimaryInput(samples,start,queue)
                    model(source,lang,guard=mode.startswith("c"),pause_aware=mode!="c_first",context=context)
                    queue.put(("resets",source.resets))
            else:
                tick=.5
                while tick*RATE<=len(samples):
                    sleep(max(0,start+tick-now()))
                    b=int(tick*RATE)
                    begin=now()
                    text=infer(samples[max(0,b-56000):b])
                    queue.put((name,tick,begin,now(),text))
                    tick+=.25
                    while tick<now()-start:tick+=.25
            queue.put(("done",name))
    except Exception:
        queue.put(("error",traceback.format_exc()))
        raise


def monitor(start,stop,stats):
    while not stop.is_set():
        line=subprocess.check_output(["nvidia-smi","--id=0",
                "--query-gpu=memory.used,utilization.gpu","--format=csv,noheader,nounits"],text=True)
        stats.append([now()-start,*map(int,line.strip().split(","))])
        stop.wait(.2)


def get(queue,children):
    while True:
        try:
            msg=queue.get(timeout=10)
            if msg[0]=="error":raise RuntimeError(msg[1])
            return msg
        except Empty:
            for p in children:
                if not p.is_alive():raise RuntimeError(f"worker exited {p.exitcode}")


def trial(mode,case,queue,children,pipes):
    script,events,samples=scenario(case)
    context=""
    if mode in ("c_v2","c_hint"):
        from cuetrack.alignment.recovery import RecoveryTracker, bilingual_context
        tracker=RecoveryTracker(script)
        if mode=="c_hint":context=bilingual_context(script)
    elif mode.startswith("c"):
        from cuetrack.alignment.script_tracker import ScriptTracker
        tracker=ScriptTracker(script)
    elif mode=="a":
        from experiments.paired_fusion import Fusion
        tracker=Fusion(script)
    else:
        tracker=Tracker(script)
    for p in pipes:p.send((samples,"en" if case=="en" else "zh",context))
    for _ in pipes:
        if get(queue,children)[0]!="ready":raise RuntimeError("Worker not ready")
    start=now()+.4
    for p in pipes:p.send(start)
    rows,stats=[],[]
    stop=Event()
    thread=Thread(target=monitor,args=(start,stop,stats),daemon=True)
    thread.start()
    end_count=0
    try:
        while end_count<len(pipes):
            msg=get(queue,children)
            if msg[0]=="resets":
                resets=msg[1]
                continue
            if msg[0]=="done":
                end_count+=1
                continue
            src,audio,begin,end,text=msg
            received=now()-start
            if mode=="a":
                pos=tracker.update(src,text,received,audio)
            else:
                pos=tracker.feed(text,received)
            at=now()-start
            rows.append(dict(src=src,audio=audio,begin=begin-start,finish=end-start,received=received,
                             at=at,ms=1000*(end-begin),tail=text,**asdict(pos)))
        wall=now()-start
    finally:
        stop.set()
        thread.join()
    assert stats
    data=dict(mode=mode,case=case,script=script,events=events,sha=hashlib.sha256(samples).hexdigest(),
              duration=len(samples)/RATE,rows=rows,wall=wall,stats=stats,text=None,resets=resets,context=context)
    if mode!="base":data["actions"]=tracker.actions
    data["summary"]=score(data)
    print(mode,case,round(wall,2),{k:v for k,v in data["summary"].items() if k!="checks"},
          "MiB",max(s[1] for s in stats),flush=True)
    return data


def run(mode,folder,cases,quant="q8"):
    ctx=mp.get_context("spawn")
    queue=ctx.Queue()
    pipes,children=[],[]
    folder.mkdir(parents=True,exist_ok=True)
    try:
        for name in (("r2","small") if mode=="a" else ("r2",)):
            client,server=ctx.Pipe()
            worker_process=ctx.Process(target=worker,args=(name,server,queue,mode,quant))
            worker_process.start()
            children.append(worker_process)
            pipes.append(client)
        for case in cases:
            data=trial(mode,case,queue,children,pipes)
            data["quant"]=quant
            (folder/f"{mode}-{case}.json").write_text(json.dumps(data,ensure_ascii=False),encoding="utf8")
        for p in pipes:p.send(None)
    finally:
        for proc in children:
            proc.join(timeout=5)
            if proc.is_alive():
                proc.terminate()
                proc.join()


if __name__=="__main__":
    arg=argparse.ArgumentParser()
    arg.add_argument("mode",choices=["base","c","c_first","a","c_v2","c_hint"])
    arg.add_argument("--cases",nargs="+",choices=(*CASES,"fresh"),default=CASES)
    arg.add_argument("--batch",default="run1")
    arg.add_argument("--quant",choices=["q4","q8"],default="q8")
    args=arg.parse_args()
    run(args.mode,ROOT/args.batch,args.cases,args.quant)
