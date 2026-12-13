# SPDX-License-Identifier: AGPL-3.0-only
"""Windows R2T2 Q8 streaming adapter for CueTrack's zero-rollback mode."""
import ctypes as c
import os
from pathlib import Path
import re
from types import SimpleNamespace

import numpy as np
from model_store import FILES, MODELS


class Native:
    def __init__(self, directory=MODELS, gpu=True):
        self.dll_dir = os.add_dll_directory(str(Path.cwd()))
        lib = self.lib = c.CDLL(str(Path.cwd() / "cue.dll"))
        lib.cue_init.argtypes = [c.c_char_p, c.c_char_p, c.c_int]
        lib.cue_marker.restype = c.c_char_p
        lib.cue_transcribe.argtypes = [c.c_void_p, c.c_int, c.c_char_p, c.c_int, c.c_void_p, c.c_int]
        audio, weights = (str(directory / item[0]).encode() for item in FILES)
        code = lib.cue_init(weights, audio, gpu)
        if code == -1:
            raise RuntimeError("未检测到可用的 Vulkan 显卡，请更新显卡驱动。仍可使用文稿库和滚轮手动翻句。")
        if code:
            raise RuntimeError(f"无法加载识别模型 ({code})。请检查可用内存和显卡驱动。")
        self.model = SimpleNamespace(max_new_tokens=4)
        self.marker = lib.cue_marker().decode()

    def warmup(self):
        # Compile Vulkan kernels for representative audio lengths before capture.
        for seconds in (.48, 1.12, 2.72, 4.32, 8, 16, 30, 44):
            state = self.init_streaming_state(context="", language="Chinese", unfixed_token_num=0)
            self.streaming_transcribe(np.zeros(round(seconds * 16000), np.float32), state)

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
    from overlay_engine import main
    main(lambda: Native(gpu="--cpu" not in sys.argv))
