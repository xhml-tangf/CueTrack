# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Small deterministic fake of the ASR backend. No model or microphone required."""
from types import SimpleNamespace
from unittest import TestCase
import numpy as np
from cuetrack.asr.stream_r2 import R2


class Chunks:
    def __init__(self,level):
        self.samples=np.full(2560+5120*11,level,dtype=np.float32)
        self.resets=[]
        self.rows=[]
    def read(self,a,b):
        self.audio=b/16000
        return self.samples[a:b]
    def emit(self,text):
        self.rows.append(text)


class GuardTests(TestCase):
    def run_case(self,text,level=.2,guard=True):
        chunks=Chunks(level)
        def transcribe(x,state):
            self.assertEqual(len(x),state.chunk_size_samples)
            self.assertLessEqual(len(x),round(chunks.audio*16000))
            if chunks.resets or len(x)>7680:
                return None,"新内容。"
            return None,text
        backend=SimpleNamespace(model=SimpleNamespace(),init_streaming_state=lambda **kw:SimpleNamespace(),
                                streaming_transcribe=transcribe)
        r=R2(0,5120,backend=backend)
        r(chunks,"zh",guard=guard)
        return chunks

    def test_stuck_middle(self):
        data=self.run_case("话说了一半")
        self.assertEqual(data.resets,[2.08])
        self.assertEqual(data.rows[-1],"话说了一半 新内容。")

    def test_fully_punctuated_pause_waits_longer(self):
        data=self.run_case("这里讲完了。")
        self.assertEqual(data.resets,[3.68])

    def test_silence_and_control(self):
        self.assertFalse(self.run_case("上个词",level=0).resets)
        self.assertFalse(self.run_case("上个词",guard=False).resets)
