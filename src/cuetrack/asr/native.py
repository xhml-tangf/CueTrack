# SPDX-License-Identifier: AGPL-3.0-only
"""Windows R2T2 Q8 streaming adapter for CueTrack's zero-rollback mode."""
import ctypes as c
import os
from pathlib import Path
import re
from types import SimpleNamespace

import numpy as np
from cuetrack.storage.model_store import FILES, MODELS, TOTAL, prepare


class Native:
    def __init__(self, report, directory=MODELS, gpu=True):
        self.dll_dir = os.add_dll_directory(str(Path.cwd()))
        lib = self.lib = c.CDLL(str(Path.cwd() / "cue.dll"))
        callback = c.CFUNCTYPE(c.c_bool, c.c_float, c.c_void_p)
        lib.cue_init_progress.argtypes = [c.c_char_p, c.c_char_p, c.c_int, callback]
        lib.cue_marker.restype = c.c_char_p
        lib.cue_transcribe.argtypes = [c.c_void_p, c.c_int, c.c_char_p, c.c_int, c.c_void_p, c.c_int]
        audio, weights = (str(directory / item[0]).encode() for item in FILES)
        self.last = None
        @callback
        def progress(value, encoder):
            step = ("encoder" if encoder else "weights", int(value*100))
            if self.last != step:
                report(*step, 100)
                self.last = step
            return True
        self.progress = progress
        code = lib.cue_init_progress(weights, audio, gpu, progress)
        if code == -1:
            raise RuntimeError("未检测到可用的 Vulkan 显卡，请更新显卡驱动。仍可使用文稿库和滚轮手动翻句。")
        if code:
            raise RuntimeError(f"无法加载识别模型 ({code})。请检查可用内存和显卡驱动。")
        self.model = SimpleNamespace(max_new_tokens=4)
        self.marker = lib.cue_marker().decode()

    def warmup(self, report):
        # Compile Vulkan kernels for representative audio lengths before capture.
        lengths = (.48, 1.12, 2.72, 4.32, 8, 16, 30, 44)
        for i, seconds in enumerate(lengths):
            state = self.init_streaming_state(context="", language="Chinese", unfixed_token_num=0)
            self.streaming_transcribe(np.zeros(round(seconds * 16000), np.float32), state)
            report("warmup", i+1, len(lengths))

    def init_streaming_state(self, *, context, language, unfixed_token_num, **kwargs):
        if unfixed_token_num:
            raise ValueError("Only stable streaming is supported")
        prompt = (f"<|im_start|>system\n{context}<|im_end|>\n"
                  f"<|im_start|>user\n{self.marker}<|im_end|>\n"
                  f"<|im_start|>assistant\nlanguage {language}<asr_text>")
        return SimpleNamespace(prompt=prompt, text="", audio=np.empty(0, np.float32))

    def streaming_transcribe(self, buf, state):
        state.audio = np.concatenate((state.audio, buf))
        out = c.create_string_buffer(16384)
        size = self.lib.cue_transcribe(state.audio.ctypes.data, state.audio.size,
                                      (state.prompt + state.text).encode(), self.model.max_new_tokens,
                                      out, len(out))
        if size < 0:
            raise RuntimeError(f"音频解码失败 ({size})")
        delta = out.raw[:size].decode("utf8", "ignore").split("|", 1)[0]
        state.text = re.sub(r"(?<=[一-鿿])\s+(?=[一-鿿])", "", state.text + delta)
        return None, state.text


if __name__ == "__main__":
    import sys
    from cuetrack.asr.overlay_engine import main
    def load(report):
        def on_file(stage, done):
            if stage == "下载语音模型":
                report("download", done, TOTAL)
            elif stage != "模型已就绪":
                report("verify")
        prepare(on_file)
        report("weights")
        return Native(report, gpu="--cpu" not in sys.argv)
    main(load)
