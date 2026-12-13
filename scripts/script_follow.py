# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""C: Windows file/mic -> local WSL GPU -> JSON prompt positions. No audio files written."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Thread
from time import perf_counter, sleep
import numpy as np

RATE=16000
from cuetrack import ROOT


class LiveInput:
    samples=None

    def __init__(self,script,output):
        from cuetrack.alignment.spoken_tracker import SpokenTracker
        self.tracker=SpokenTracker(script)
        self.script=script
        self.output=output
        self.resets=[]
        self.start=perf_counter()
        self.status=None

    def read(self,a,b):
        data=sys.stdin.buffer.read((b-a)*4)
        if not data:return None
        self.audio=(a+len(data)//4)/RATE
        x=np.frombuffer(data,dtype="<f4")
        return np.pad(x,(0,b-a-len(x)))

    def emit(self,text):
        seconds=perf_counter()-self.start
        p=self.tracker.feed(text,seconds)
        if p.advanced or p.status!=self.status or self.resets:
            line=dict(**asdict(p),seconds=round(seconds,3),audio=self.audio,
                      sentence=self.script[p.prompt_line],
                      peek_sentence=None if p.peek_line is None else self.script[p.peek_line],
                      restarted=bool(self.resets))
            print(json.dumps(line,ensure_ascii=False),file=self.output,flush=True)
            self.resets.clear()
        self.status=p.status


def engine():
    # Keep native decoder traces separate from JSON. No user audio/transcripts in logs.
    output=os.fdopen(os.dup(1),"w",encoding="utf8")
    with open(os.devnull,"w") as dev:
        os.dup2(dev.fileno(),1)
        os.dup2(dev.fileno(),2)
    try:
        import torch
        from cuetrack.asr.stream_r2 import R2
        from cuetrack.asr.replay import Trial
        torch.set_num_threads(3)
        script,lang=json.loads(sys.stdin.buffer.readline())
        with torch.inference_mode():
            model=R2(0,5120)
            model(Trial(["warmup"],np.zeros(32000,np.float32),True),lang)
            live=LiveInput(script,output)
            live.start=perf_counter()
            print('{"ready":true}',file=output,flush=True)
            model(live,lang,guard=True)
    except Exception as exc:
        print(json.dumps(dict(error=str(exc))),file=output,flush=True)
        raise


def produce(args):
    if args.audio:
        from faster_whisper.audio import decode_audio
        y=np.pad(decode_audio(str(args.audio),sampling_rate=RATE),(0,RATE))
        start=perf_counter()
        for i in range(0,len(y),1280):
            buf=y[i:i+1280]
            sleep(max(0,start+(i+len(buf))/RATE-perf_counter()))
            yield buf
    else:
        import sounddevice as sd
        with sd.InputStream(device=args.device,samplerate=RATE,channels=1,
                            dtype="float32",blocksize=1280) as mic:
            while True:
                data,overflow=mic.read(1280)
                if overflow:print("Microphone overflow",file=sys.stderr)
                yield data[:,0]


def start():
    from experiments.follow import split_script
    sys.stdout.reconfigure(encoding="utf-8")
    arg=argparse.ArgumentParser()
    arg.add_argument("script",type=Path)
    arg.add_argument("--lang",choices=["zh","en","mix"],default="mix")
    arg.add_argument("--device",type=int)
    src=arg.add_mutually_exclusive_group(required=True)
    src.add_argument("--audio",type=Path)
    src.add_argument("--mic",action="store_true")
    args=arg.parse_args()
    script=split_script(args.script.read_text(encoding="utf-8-sig"))
    if not script:arg.error("empty script")
    command=["bash","-lc","source scripts/stream_env.sh r2 && exec python -u -m scripts.script_follow --engine"]
    if os.name=="nt":command.insert(0,"wsl.exe")
    with subprocess.Popen(command,cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
        try:
            child.stdin.write((json.dumps([script,args.lang])+"\n").encode())
            child.stdin.flush()
            ready=child.stdout.readline()
            if not ready or not json.loads(ready).get("ready"):
                raise RuntimeError(ready.decode() or "WSL engine failed to initialize")
            print(ready.decode().strip(),flush=True)
            def display():
                for line in child.stdout:
                    print(line.decode("utf8").rstrip(),flush=True)
            reader=Thread(target=display,daemon=True)
            reader.start()
            for x in produce(args):
                child.stdin.write(x.astype("<f4",copy=False).tobytes())
                child.stdin.flush()
        finally:
            child.stdin.close()
        reader.join()
        if child.wait():raise RuntimeError("WSL engine failed")


if __name__=="__main__":
    if sys.argv[1:]==["--engine"]:engine()
    else:
        try:start()
        except KeyboardInterrupt:pass
