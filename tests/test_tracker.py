# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
import unittest

from cuetrack.alignment.tracker import Tracker, units


class TrackerTest(unittest.TestCase):
    def test_peek_preserves_unread_suffix(self):
        follow = Tracker(["我们来看人工智能", "请看这里"])
        self.assertIsNone(follow.feed("我们来", 1).peek_line)
        p = follow.feed("我们来看人工", 2)
        self.assertEqual((p.line, p.offset, p.prompt_line, p.peek_line), (0, 6, 0, 1))
        p = follow.feed("我们来看人工智能", 3)
        self.assertEqual((p.line, p.prompt_line, p.peek_line), (0, 1, None))
        self.assertIsNone(follow.feed("人工智能请看这里", 4).peek_line)

    def test_mixed_speech(self):
        self.assertEqual(units("嗯，Zoom １２"), ("zoom", "一", "二"))

    def test_homophones_and_next_sentence_preview(self):
        follow = Tracker(["我们来看人工智能。", "接下来讨论预算。"])
        first = follow.feed("我们来看人工只能", 1)
        self.assertEqual((first.line, first.offset, first.prompt_line), (0, 8, 1))
        second = follow.feed("人工只能接下来讨论", 2)
        self.assertEqual((second.line, second.offset), (1, 5))

    def test_hold_and_resume(self):
        follow = Tracker(["今天发布年度报告", "项目预算下周公布"])
        follow.feed("今天发布年度报告", 1)
        hold = follow.feed("突然想起来昨天忘记拿雨伞", 4)
        self.assertEqual((hold.line, hold.status), (0, "hold"))
        self.assertEqual(follow.feed("顺便说一句项目预算", 5).line, 1)

    def test_backwards_jump_and_pause(self):
        follow = Tracker(["海面上的风平静了", "下午我们会到达车站", "周末一起参加运动会"])
        follow.feed("海面上的风平静了", 1)
        follow.feed("下午我们会到达车站", 2)
        follow.feed("周末一起参加运动会", 3)
        self.assertEqual(follow.feed("", 6).line, 2)
        self.assertEqual(follow.feed("海面上的风", 6.3).line, 2)
        self.assertEqual(follow.feed("海面上的风平静了", 6.6).line, 0)

    def test_repeated_short_words_and_old_results(self):
        follow = Tracker(["大家好", "谢谢大家今天来到这里", "大家好"])
        follow.feed("大家好", 1)
        self.assertFalse(follow.feed("大家好", 1.5).advanced)
        self.assertEqual(follow.feed("好", 2).line, 0)
        with self.assertRaises(ValueError):
            follow.feed("过期结果", 1)

    def test_already_read_prefix_does_not_pull_across_gap(self):
        follow = Tracker(["刚刚完成这次设计", "请来会议室集合"])
        follow.feed("刚刚完成这次设计", 1)
        self.assertFalse(follow.feed("完成这次设计于是", 2).advanced)


if __name__ == "__main__":
    unittest.main()
