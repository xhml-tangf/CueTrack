# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Streaming bilingual Zipformer. Greedy, one symbol per frame."""
from pathlib import Path
import numpy as np
import torch
import torchaudio
import onnxruntime as ort

class Zip:
    def __init__(self):
        path=Path("models/zip")
        opt=ort.SessionOptions()
        opt.intra_op_num_threads=2
        def load(key):
            session=ort.InferenceSession(str(next(path.glob(key+"-*.onnx"))),opt,providers=["CUDAExecutionProvider","CPUExecutionProvider"])
            if session.get_providers()[0]!="CUDAExecutionProvider":raise RuntimeError("CUDA required")
            return session
        self.encoder,self.decoder,self.joiner=map(load,["encoder","decoder","joiner"])
        self.tokens={int(i):w for w,i in (s.rsplit(maxsplit=1) for s in (path/"tokens.txt").read_text().splitlines())}
    def __call__(self,t,lang):
        states=[np.zeros([1 if isinstance(v,str) else v for v in i.shape],
                 np.int64 if "int64" in i.type else np.float32) for i in self.encoder.get_inputs()[1:]]
        keys=[d.name for d in self.encoder.get_inputs()]
        ids=[-1,0]
        def decode():
            return self.decoder.run(None,{"y":np.array([ids[-2:]],np.int64)})[0].reshape(1,-1)
        dec=decode()
        text=""
        for a in range(0,len(t.samples),5120):
            buf=t.read(a,a+38*160+400)
            feats=torchaudio.compliance.kaldi.fbank(torch.from_numpy(buf)[None],dither=0,
                    sample_frequency=16000,num_mel_bins=80,high_freq=-400,snip_edges=True)
            out,*states=self.encoder.run(None,dict(zip(keys,[feats.numpy()[None],*states])))
            for v in out[0]:
                j=int(self.joiner.run(None,{"encoder_out":v[None],"decoder_out":dec})[0].argmax())
                if j not in (0,2):
                    ids.append(j)
                    text+=self.tokens[j].replace("▁"," ")
                    dec=decode()
            t.emit(text)
        return text
