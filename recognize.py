# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Offline, single-stream CUDA inference on causal audio windows."""
import os
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parent
os.environ["HF_HUB_OFFLINE"] = "1"
bin_dir = ROOT / "gpu" / "bin"
if os.name == "nt" and bin_dir.is_dir():
    os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ["PATH"]
    dll_dir = os.add_dll_directory(str(bin_dir))

import numpy as np
from faster_whisper import WhisperModel
from scenarios import RATE


class Whisper:
    def __init__(self, name):
        local = ROOT / "models" / name
        self.model = WhisperModel(str(local) if local.is_dir() else name,
                                  download_root=str(ROOT / "models"), local_files_only=True,
                                  device="cuda", compute_type="float16")
        if self.model.model.device != "cuda":
            raise RuntimeError("Benchmark requires NVIDIA CUDA")
        self.read(np.zeros(RATE, np.float32))

    def read(self, audio):
        segments, _ = self.model.transcribe(
            audio, language="zh", beam_size=1, temperature=0, condition_on_previous_text=False,
            without_timestamps=True, max_new_tokens=80, vad_filter=False,
        )
        return "".join(segment.text for segment in segments).strip()


def replay(model, samples, tick=0.25, window=3.5, realtime=False):
    """Drop stale requests if inference overruns. Never consume a future sample."""
    start = time.perf_counter()
    step, width = round(tick*RATE), round(window*RATE)
    cursor = min(2 * step, width)
    while cursor <= len(samples):
        if realtime:
            time.sleep(max(0, start + cursor/RATE - time.perf_counter()))
            ready = time.perf_counter() - start
            cursor = min(len(samples), max(cursor, int(ready*RATE)))
        else:
            ready = cursor / RATE
        buf = samples[max(0, cursor-width):cursor]
        begin = time.perf_counter()
        text = model.read(buf)
        elapsed = time.perf_counter()-begin
        yield dict(audio=cursor/RATE, available=ready+elapsed, inference_ms=elapsed*1000, text=text)
        cursor = max(cursor//step+1, int((ready+elapsed)*RATE/step+0.999999)) * step
