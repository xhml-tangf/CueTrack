# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
import threading
import time
import unittest
from unittest.mock import Mock

import numpy as np

from experiments.hybrid import needs_help, stream_audio
from benchmarks.scenarios import RATE
from cuetrack.alignment.tracker import Tracker


class AsyncTest(unittest.TestCase):
    script = ["今天发布年度报告", "项目预算下周公布"]

    def test_silence_and_cooldown(self):
        tracker = Tracker(self.script)
        audio = np.ones(RATE, np.float32)
        self.assertFalse(needs_help(tracker, 3, 0, audio*0))
        self.assertFalse(needs_help(tracker, 3, 2.5, audio))
        self.assertTrue(needs_help(tracker, 3, 2, audio))
        tracker.feed("今天发布", 3)
        self.assertFalse(needs_help(tracker, 3.5, 2, audio))

    def test_turbo_corrects_stationary_cursor(self):
        audio = np.ones(round(1.25*RATE), np.float32)
        small = Mock()
        small.read.return_value = "说个题外话"
        turbo = Mock()
        turbo.read.return_value = "今天发布年度报告"
        rows = list(stream_audio(self.script, audio, small, turbo))
        self.assertEqual(rows[-1]["source"], "turbo")
        self.assertTrue(rows[-1]["position"]["advanced"])
        self.assertEqual(rows[-1]["position"]["prompt_line"], 1)
        self.assertEqual(turbo.read.call_count, 1)

    def test_pending_turbo_does_not_block_or_undo_small(self):
        audio = np.ones(round(1.5*RATE), np.float32)
        ready = threading.Event()
        def primary(x):
            if len(x) == len(audio):
                ready.set()
                return "今天发布年度报告"
            return ""
        def secondary(x):
            if not ready.wait(2):
                raise AssertionError("Small was blocked by Turbo")
            time.sleep(.03)
            return "今天发布"
        rows = list(stream_audio(self.script, audio, Mock(read=primary), Mock(read=secondary)))
        self.assertEqual(rows[-2]["position"]["prompt_line"], 1)
        self.assertEqual(rows[-1]["ignored"], "superseded")
        self.assertNotIn("position", rows[-1])


if __name__ == "__main__":
    unittest.main()
