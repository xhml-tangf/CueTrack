# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Youdao R2T2 streaming, native CUDA llama.cpp GGUF, stable outputs."""
import numpy as np

class R2:
    def __init__(self,unfixed,step,quant="q8",*,backend=None):
        self.unfixed=unfixed
        self.step=step
        if backend is not None:
            self.model=backend
            return
        from r2t2_llama import R2T2LlamaASRModel
        directory,weights={"q4":("models/r2q4","Q4_K_M"),"q8":("models/r2","Q8_0")}[quant]
        self.model=R2T2LlamaASRModel.LlamaNative("models/r2",directory,n_ctx=4096,n_batch=1024,
                                                model_gguf_name=f"Confucius4-R2T2-{weights}.gguf",
                                                mmproj_gguf_name="mmproj-Confucius4-R2T2-Q8_0.gguf",
                                                n_threads=4,use_gpu=True,n_gpu_layers=-1,max_new_tokens=4)
    def check_audio(self, samples, language, context):
        """Independent short decode. Leave the live text and token budget intact."""
        state = self.model.init_streaming_state(
            context=context, language=language, unfixed_chunk_num=0,
            unfixed_token_num=0, chunk_size_sec=.16)
        state.chunk_size_samples = len(samples)
        state.chunk_size_sec = len(samples) / 16000
        budget = self.model.model.max_new_tokens
        try:
            self.model.model.max_new_tokens = 10
            return self.model.streaming_transcribe(samples, state)[1]
        finally:
            self.model.model.max_new_tokens = budget

    def __call__(self,t,lang,guard=False, *, pause_aware=True,context=""):
        def reset():
            return self.model.init_streaming_state(context=context,language="English" if lang=="en" else "Chinese",
                   unfixed_chunk_num=0,unfixed_token_num=self.unfixed,chunk_size_sec=.16)
        state=reset()
        silent_steps=0
        prefix=""
        recent=[]
        begin=0
        n=self.step//1280+2
        prev=""
        live=t.samples is None
        session_start=0
        while live or begin<len(t.samples):
            if live and begin-session_start>=45*16000:
                t.rollover()
                session_start=begin
                state=reset()
                silent_steps=0
                recent=[]
                prefix=prev=""
                n=self.step//1280+2
            width=self.step+(2560 if begin==session_start else 0)
            buf=t.read(begin,begin+width)
            if buf is None:break
            state.chunk_size_samples=width
            state.chunk_size_sec=width/16000
            self.model.model.max_new_tokens=n
            _,text=self.model.streaming_transcribe(buf,state)
            if guard:
                recent=(recent+[buf])[-5:]
                silent_steps=silent_steps+1 if text==prev else 0
                boundary=pause_aware and text.rstrip().endswith(tuple("。！？.!?"))
                if silent_steps>=(10 if boundary else 5) and sum(float(np.mean(x*x))>1e-4 for x in recent)>=3:
                    # Only reprocess samples already received. Do not reset the script cursor.
                    prefix+=text+" "
                    state=reset()
                    replay=np.concatenate(recent)[-5*self.step:]
                    state.chunk_size_samples=len(replay)
                    state.chunk_size_sec=len(replay)/16000
                    self.model.model.max_new_tokens=24
                    _,text=self.model.streaming_transcribe(replay,state)
                    prev=""
                    recent=[]
                    silent_steps=0
                    t.resets.append(t.audio)
            n=self.step//1280 if len(text)>len(prev) else min(self.step//640,n+1)
            prev=text
            begin+=width
            t.emit(prefix+text)
        return prefix+text
