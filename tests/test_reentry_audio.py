# SPDX-License-Identifier: AGPL-3.0-only
"""The live and second decodes must corroborate each other after a pause."""
import unittest
from unittest.mock import Mock

import numpy as np

from cuetrack.alignment.spoken_tracker import SpokenTracker
from cuetrack.asr.reentry import SpeechWindow
from cuetrack.asr.stream_r2 import R2


INTRO = "开始今天的会议"
ASIDE = INTRO + "刚才说了别的事"
GAP = "项目安排与审核意见需要交由下一轮会议共同审议"


def after_aside(*lines):
    tracker = SpokenTracker([INTRO, GAP, *lines])
    tracker.feed(INTRO, .5)
    assert tracker.checkpoint() is None
    tracker.feed(ASIDE, 2.5)
    return tracker


class ReentryAudioTests(unittest.TestCase):
    def test_batched_final_syllable(self):
        t = after_aside("hello 你好世界")
        self.assertFalse(t.feed(ASIDE + "哈", 3).advanced)
        self.assertEqual(t.feed(ASIDE + "哈罗你好", 3.32).line, 2)

    def test_single_update_does_not_jump(self):
        t = after_aside("hello 你好世界")
        self.assertFalse(t.feed(ASIDE + "哈罗你好", 2.82).advanced)

    def test_verified_after_pause_only(self):
        for pause, result, success in [(0, "好 loud", False), (.25, "好老", False),
                                       (.25, "很 loud", False), (.25, "好 loud", True)]:
            with self.subTest(pause=pause, result=result):
                t = after_aside("How loud should we speak")
                w = SpeechWindow()
                decoder = Mock()
                decoder.check_audio.return_value = result
                w.push(np.zeros(int(pause*16000)+160, np.float32), t)
                w.push(np.ones(11200, np.float32), t)
                self.assertFalse(t.feed(ASIDE+"好老", 3.2).advanced)
                self.assertIsNone(w.check(t, decoder, 3.2))
                decoder.check_audio.assert_not_called()
                w.push(np.ones(5120, np.float32), t)
                t.feed(ASIDE+"好老", 3.52)
                pos = w.check(t, decoder, 3.52)
                self.assertEqual(bool(pos), success)
                if success:
                    self.assertEqual((pos.line, pos.offset, pos.status), (2, 2, "tracking"))
                    self.assertIsNone(t.pending)
                self.assertIsNone(w.check(t, decoder, 3.84))
                self.assertEqual(decoder.check_audio.call_count, int(bool(pause)))

    def test_reject_shared_sounds_and_prefixes_in_body(self):
        for target, other, text in [("How loud should we speak", "这句话里有好老两个字", "好老"),
                                    ("天气变化明显", "我想说天气变化", "天气变")]:
            t = after_aside(target, other)
            mark = t.checkpoint()
            t.feed(ASIDE+text, 3.2)
            self.assertIsNone(t.opening(mark))

    def test_reject_changed_history_and_unrelated_check(self):
        t = after_aside("城市交通方案需要研究")
        mark = t.checkpoint()
        t.feed(ASIDE+"城市交", 3.2)
        self.assertIsNone(t.opening(mark))
        t.feed(ASIDE+"城市交错", 3.4)
        self.assertEqual(t.opening(mark), (2, 4))
        self.assertIsNone(t.confirm_opening(2, 4, "城市郊区", 3.4))
        t.feed(ASIDE[:-1]+"啦城市交通", 3.52)
        self.assertIsNone(t.opening(mark))

    def test_restore_budget_after_exception(self):
        r = R2.__new__(R2)
        r.model = Mock()
        r.model.model.max_new_tokens = 4
        r.model.streaming_transcribe.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            r.check_audio(np.zeros(16000, np.float32), "Chinese", "")
        self.assertEqual(r.model.model.max_new_tokens, 4)

    def test_english_spelling_variant_needs_distinct_updates(self):
        t = after_aside("okay 明天继续讨论")
        self.assertFalse(t.feed(ASIDE+"OK", 3.2).advanced)
        self.assertEqual(t.feed(ASIDE+"OK明天", 3.52).line, 2)
        t = after_aside("okay 明天继续讨论", "我明天上班")
        t.feed(ASIDE+"OK", 3.2)
        self.assertFalse(t.feed(ASIDE+"OK明天", 3.52).advanced)

    def test_corrected_first_word_requires_full_confirmation(self):
        t = after_aside("Winter in London is cold")
        mark = t.checkpoint()
        t.feed(ASIDE+"winner in", 3.2)
        t.feed(ASIDE+"winner in London", 3.52)
        self.assertEqual(t.opening(mark), (2, 3))
        self.assertIsNone(t.confirm_opening(2, 3, "winner in London", 3.52))
        self.assertEqual(t.confirm_opening(2, 3, "winter in London", 3.52).offset, 3)

    def test_mixed_term_needs_matching_context_and_unique_location(self):
        for duplicate in (False, True):
            t = after_aside("关于这次 design 的讨论",
                            "上次的 design" if duplicate else "另一段发言")
            mark = t.checkpoint()
            t.feed(ASIDE+"关掉这盏", 3.2)
            t.feed(ASIDE+"关掉这盏 design", 3.52)
            if duplicate:
                self.assertIsNone(t.opening(mark))
            else:
                self.assertEqual(t.opening(mark), (2, 5))
                self.assertIsNone(t.confirm_opening(2, 5, "关掉电源 design", 3.52))
                self.assertEqual(t.confirm_opening(2, 5, "关掉这边 design", 3.52).line, 2)

    def test_aside_cannot_borrow_previous_line_score_for_one_character(self):
        t = SpokenTracker(["你说的对不对", "你要多久才能完成"])
        t.feed("你说的对不对", .5)
        p = t.feed("你说的对不对如果你", 1.7)
        self.assertEqual(p.line, 0)

    def test_repeated_short_sounds_do_not_skip_a_line(self):
        t = SpokenTracker(["会议结束", "继续发言", "很好很好非常好"])
        t.feed("会议结束", .5)
        t.feed("会议结束先说很好", 3.2)
        self.assertEqual(t.feed("会议结束先说很好很", 3.52).line, 0)

    def test_optional_pass_failure_disables_only_recheck(self):
        t = after_aside("How loud should we speak")
        w = SpeechWindow()
        w.push(np.zeros(3200, np.float32), t)
        w.push(np.ones(16000, np.float32), t)
        decoder = Mock()
        decoder.check_audio.side_effect = RuntimeError()
        t.feed(ASIDE+"好老", 3.2)
        self.assertIsNone(w.check(t, decoder, 3.2))
        self.assertTrue(w.disabled)
        self.assertTrue(t.feed(ASIDE+"好老项目安排与审核意见", 3.52).advanced)

    def test_rollover_keeps_aside_but_not_unconfirmed_jump(self):
        t = after_aside("天气变化明显需要准备雨具")
        t.feed(ASIDE+"天气", 3)
        t.rollover()
        self.assertIsNone(t.pending)
        self.assertFalse(t.feed("天", 3.5).advanced)
        self.assertEqual(t.feed("天气变化明", 3.82).line, 2)
        self.assertFalse(t._lost_boundary)

    def test_homophone_after_unrelated_words(self):
        t = SpokenTracker(["今天发布三十一号", "我只是提醒一下"])
        t.feed("今天发布三十一号", .5)
        t.feed("今天发布三十一号三块二", 1.)
        p = t.feed("今天发布三十一号三块二四十一只", 1.4)
        self.assertEqual(p.line, 0)

    def test_common_fragment_inside_next_line(self):
        t = SpokenTracker(["你看看对不对", "我们会不会有这样的机会"])
        t.feed("你看看对不对", .5)
        p = t.feed("你看看对不对没对地心应该没有这样", 3)
        self.assertEqual(p.line, 0)

    def test_shared_english_pair_after_translated_lead_in(self):
        t = after_aside("随后 next week 再说", "follow up next week")
        mark = t.checkpoint()
        t.feed(ASIDE+"随后", 3.2)
        self.assertFalse(t.feed(ASIDE+"随后 next week", 3.52).advanced)
        self.assertIsNone(t.opening(mark))

    def test_english_interjection_cannot_borrow_last_sentence(self):
        t = SpokenTracker(["welcome to London", "yes I agree with that"])
        t.feed("welcome to London", .5)
        t.feed("welcome to London well", .82)
        self.assertEqual(t.feed("welcome to London well yes", 1.14).line, 0)
