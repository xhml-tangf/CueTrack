# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Persistent local worker. New generations reset both ASR and script state."""
from contextlib import nullcontext
import base64
import json
import os
import sys
from time import perf_counter


class Replaced(Exception):
    def __init__(self,message):
        self.message=message


class Feed:
    samples=None

    def __init__(self,cmd,send):
        from cuetrack.alignment.spoken_tracker import SpokenTracker
        from cuetrack.asr.reentry import SpeechWindow
        self.tracker=SpokenTracker(cmd["script"])
        self.window=SpeechWindow()
        self.send=send
        self.gen=cmd["gen"]
        line,word=cmd["start"]
        if not 0<=line<len(self.tracker.lines) or not 0<=word<len(self.tracker.lines[line]):
            raise ValueError("Invalid starting position")
        if line or word:
            self.tracker.cursor=sum(map(len,self.tracker.lines[:line]))+word-1
            self.tracker.last_move=0.
        self.buffer=bytearray()
        self.resets=[]
        self.start=perf_counter()

    def rollover(self):
        self.tracker.rollover()
        self.window.checkpoint=None
        self.window.waiting=None

    def read(self,a,b):
        import numpy as np
        size=(b-a)*4
        while len(self.buffer)<size:
            raw=sys.stdin.buffer.readline()
            if not raw:return None
            if raw.startswith(b"@"):
                self.buffer.extend(base64.b64decode(raw[1:]))
            else:
                raise Replaced(json.loads(raw))
        buf=bytes(self.buffer[:size])
        del self.buffer[:size]
        self.audio=b/16000
        block=np.frombuffer(buf,dtype="<f4").copy()
        self.window.push(block,self.tracker)
        return block

    def emit(self,text):
        now=perf_counter()-self.start
        p=self.tracker.feed(text,now)
        if self.resets:
            self.window.checkpoint=None
        elif p.status=="hold" and now-self.audio<.48:
            p=self.window.check(self.tracker,self.decoder,now) or p
        self.send("progress",gen=self.gen,line=p.line,offset=p.offset,prompt=p.prompt_line,
                  advanced=bool(p.advanced),status=p.status,audio=self.audio,restarted=bool(self.resets))
        self.resets.clear()


def main(native=None):
    out=os.fdopen(os.dup(1),"w",encoding="utf8")
    with open(os.devnull,"w") as dev:
        os.dup2(dev.fileno(),1)
        os.dup2(dev.fileno(),2)
    def send(kind,**kwargs):
        print(json.dumps(dict(kind=kind,**kwargs)),file=out,flush=True)
    def report(stage,done=0,total=0):
        send("loading",stage=stage,done=done,total=total)
    try:
        report("engine")
        import numpy as np
        from cuetrack.asr.stream_r2 import R2
        from cuetrack.alignment.script_tracker import dictionary
        if native is None:
            import torch
            torch.set_num_threads(3)
            mode=torch.inference_mode()
        else:
            mode=nullcontext()
        with mode:
            if native is None:
                from cuetrack.asr.replay import Trial
                report("weights")
                model=R2(0,5120)
                class Warmup(Trial):
                    def emit(self,text):
                        super().emit(text)
                        report("warmup",round(self.clock*16000),len(self.samples))
                report("warmup")
                model(Warmup(["warmup"],np.zeros(32000,np.float32),True),"zh")
            else:
                model=R2(0,5120,backend=native(report))
                report("warmup")
                model.model.warmup(report)
            report("dictionary")
            dictionary()
            send("ready")
            cmd=None
            while True:
                if cmd is None:
                    raw=sys.stdin.buffer.readline()
                    if not raw:break
                    if raw.startswith(b"@"):continue
                    cmd=json.loads(raw)
                if cmd["cmd"]=="quit":break
                if cmd["cmd"]=="start":
                    try:
                        send("aligning",gen=cmd["gen"])
                        feed=Feed(cmd,send)
                        feed.decoder=model
                        send("started",gen=feed.gen)
                        model(feed,cmd["lang"],guard=True)
                    except Replaced as swap:
                        cmd=swap.message
                        continue
                cmd=None
    except Exception as exc:
        send("error",detail=str(exc)[:350])
        raise


if __name__=="__main__":
    main()
