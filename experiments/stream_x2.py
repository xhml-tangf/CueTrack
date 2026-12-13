# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""X2 official live loop on a single 8 GiB device with NF4 decoder weights."""
import sys
from pathlib import Path
from time import perf_counter, sleep
import torch
from transformers import AutoProcessor, BitsAndBytesConfig, VoxtralRealtimeForConditionalGeneration

sys.path.insert(0,str(Path("results/stream/x2/demo").resolve()))
from engine_adaptive import AdaptiveSession, synchronize_model_devices
from models.voxtral_asr.data import disable_adarms_delay_conditioning
from models.voxtral_asr.language_tag import attach_language_tag_embed

class TimedSession(AdaptiveSession):
    def _flush_gpu_spans(self):
        # The encoder can add more events during synchronize. Drain only a
        # snapshot taken before the synchronization, leaving later events queued.
        with self._gpu_span_lock:
            spans,self._gpu_spans=self._gpu_spans,[]
        synchronize_model_devices(self.model,self._lm_device,self._enc_device)
        for kind,start,end in spans:
            end.synchronize()
            seconds=start.elapsed_time(end)/1000.
            if kind=="enc":self._enc_wall_s+=seconds
            else:self._lm_wall_s+=seconds

class X2:
    def __init__(self,listen=1):
        self.listen=listen
        root="models/x2"
        self.p=AutoProcessor.from_pretrained(root)
        quant=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type="nf4",
                 bnb_4bit_compute_dtype=torch.bfloat16,
                 llm_int8_skip_modules=["audio_tower","multi_modal_projector","lm_head"])
        self.m=VoxtralRealtimeForConditionalGeneration.from_pretrained(root,dtype=torch.bfloat16,
                 device_map={"":"cuda:0"},quantization_config=quant).eval()
        attach_language_tag_embed(self.m,model_path=root,require_checkpoint_weights=True)
        disable_adarms_delay_conditioning(self.m)
        print("CUDA MiB",torch.cuda.memory_allocated()//1048576,flush=True)

    def __call__(self,t,lang):
        session=TimedSession(self.m,self.p,verbose=False,enable_offline=False,listen_chunk_size=self.listen)
        session.set_language_id({"zh":0,"en":1,"mix":2}[lang])
        session.start()
        end=perf_counter()+90
        while not session.warmup_done:
            if session.error or perf_counter()>end:
                session.abort()
                raise RuntimeError(session.error or "preheat timed out")
            sleep(.003)
        t.start=perf_counter()
        # Record each change at the time it actually becomes available.
        prior=""
        for a in range(0,len(t.samples),1280):
            due=t.start+min(a+1280,len(t.samples))/16000
            while not t.fast and perf_counter()<due:
                if prior!=session.live_text:
                    prior=session.live_text
                    t.emit(prior)
                sleep(.002)
            chunk=t.read(a,min(a+1280,len(t.samples)))
            session.append_pcm(chunk)
            if session.error:
                session.abort()
                session.join(timeout=5)
                raise RuntimeError(session.error)
        session.finish_async()
        end=perf_counter()+90
        while session.is_live_running() and perf_counter()<end:
            if session.live_text!=prior:
                prior=session.live_text
                t.emit(prior)
            sleep(.002)
        session.join(timeout=5)
        if session.error or session.is_live_running():raise RuntimeError(session.error or "decode timed out")
        if not t.rows or session.live_text!=prior:t.emit(session.live_text)
        return session.live_text
