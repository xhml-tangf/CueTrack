# SPDX-License-Identifier: AGPL-3.0-only
"""Bounded second listen after an aside. Never keep audio across sessions."""
import numpy as np


class SpeechWindow:
    RATE = 16000
    FRAME = 160  # 10 ms

    def __init__(self):
        self.samples = np.empty(0, dtype=np.float32)
        self.quiet = 0
        self.onset = None
        self.checkpoint = None
        self.waiting = None
        self.stop = 0
        self.disabled = False

    def push(self, block, tracker):
        if self.disabled:
            return
        # Capture a possible phrase boundary, not an instruction to move.
        power = np.mean(block.reshape(-1, self.FRAME) ** 2, axis=1)
        for index, energy in enumerate(power):
            if energy < .008 ** 2:
                self.quiet += 1
                continue
            if self.quiet >= 16:
                self.onset = self.stop + index * self.FRAME
                self.checkpoint = tracker.checkpoint()
                self.waiting = None
            self.quiet = 0
        self.stop += len(block)
        self.samples = np.concatenate((self.samples, block))[-2*self.RATE:]

    def check(self, tracker, decoder, now):
        if self.disabled or self.onset is None or self.checkpoint is None:
            return None
        length = self.stop - self.onset
        if not .48*self.RATE <= length <= 1.8*self.RATE:
            return None
        candidate = tracker.opening(self.checkpoint)
        # For a two-syllable guess, wait one block for the final consonant.
        # Only the audio check can validate it, never a repeated ASR suffix.
        if self.waiting and self.waiting[0] == tracker.checkpoint():
            candidate = self.waiting[1]
        self.waiting = None
        if candidate and candidate[1] == 2 and length < .96*self.RATE:
            self.waiting = (tracker.checkpoint(), candidate)
            return None
        if not candidate:
            return None
        # One short pass per pause, with no committed transcript as a prompt.
        self.checkpoint = None
        clip = self.samples[-(length + 12*self.FRAME):]
        line, count = candidate
        english = tracker.lines[line][0].isascii()
        try:
            text = decoder.check_audio(clip, "English" if english else "Chinese",
                                       tracker.vocabulary if english else "")
        except RuntimeError:
            # An optional pass must never stop the primary live stream.
            self.disabled = True
            return None
        return tracker.confirm_opening(line, count, text, now)
