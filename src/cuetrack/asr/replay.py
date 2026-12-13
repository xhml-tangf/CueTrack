# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Feed finite audio to the streaming decoder for warmup and offline replay."""
from dataclasses import asdict
from time import perf_counter, sleep

import numpy as np

from cuetrack.alignment.tracker import Tracker

RATE = 16000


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
