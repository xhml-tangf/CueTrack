# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Nemotron 3.5 via Hugging Face streaming generation, no endpoint flush."""
import numpy as np
import torch
from transformers import AutoProcessor, Nemotron3_5AsrForRNNT

class NV:
    def __init__(self,lookahead=3,mix_language="auto"):
        self.mix_language=mix_language
        self.p=AutoProcessor.from_pretrained("models/nv")
        self.p.set_num_lookahead_tokens(lookahead)
        self.m=Nemotron3_5AsrForRNNT.from_pretrained("models/nv",dtype=torch.float32).eval().cuda()
        print("stream latency setting",self.p.streaming_latency_ms,flush=True)

    def __call__(self,t,lang):
        p=self.p
        language={"zh":"zh-CN","en":"en-US","mix":self.mix_language}[lang]
        token_ids=[]
        blank=self.m.config.blank_token_id
        class Capture:
            def put(self,token):
                token_ids.extend(int(i) for i in token.flatten().tolist() if int(i)!=blank)
            def end(self): pass
        def chunks():
            first=True
            hop=p.feature_extractor.hop_length
            fft=p.feature_extractor.n_fft
            frame=0
            while True:
                n=p.num_mel_frames_first_audio_chunk if first else p.num_mel_frames_per_audio_chunk
                end=(frame+n-1)*hop+fft//2
                left=frame*hop-fft//2
                chunk=t.read(max(0,left),end)
                if not first and left<0:
                    chunk=np.pad(chunk,(-left,0))
                batch=p(chunk,sampling_rate=16000,is_streaming=True,is_first_audio_chunk=first,
                        language=language,return_tensors="pt")
                # Retain only complete frames. center=True pads the first chunk on the right.
                yield batch.input_features[:,:n]
                t.emit(p.tokenizer.decode(token_ids,skip_special_tokens=True,group_tokens=False))
                if end>=len(t.samples):break
                frame+=n
                first=False
        out=self.m.generate(input_features=chunks(),num_lookahead_tokens=p.default_num_lookahead_tokens,
             prompt_ids=p._resolve_prompt_ids(language,1).cuda(),streamer=Capture(),
             max_new_tokens=3000)
        text=p.tokenizer.decode(token_ids,skip_special_tokens=True,group_tokens=False)
        if not t.rows or text[-60:]!=t.rows[-1]["tail"]:t.emit(text)
        return text
