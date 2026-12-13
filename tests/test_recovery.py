# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Negative and positive cases independent of the timing fixtures."""
import unittest
from cuetrack.alignment.recovery import RecoveryTracker, bilingual_context


def at_start(*targets):
    t=RecoveryTracker(["开始今天的会议","项目安排与审核意见需要交由下一轮会议共同审议",*targets])
    t.feed("开始今天的会议",.5)
    def send(s,at):
        return t.feed("开始今天的会议 刚才说了别的事 "+s,at)
    return send


class ReentryTests(unittest.TestCase):
    def test_two_independent_updates(self):
        send=at_start("Winter temperatures dropped rapidly")
        self.assertFalse(send("Winter",3).advanced)
        self.assertEqual(send("Winter temperatures dropped",3.3).line,2)

    def test_no_repeat_confirmation(self):
        send=at_start("Winter temperatures dropped rapidly")
        for t in (3.,3.3,3.6):
            self.assertFalse(send("Winter temperatures dropped",t).advanced)

    def test_prefix_shared_with_another_sentence(self):
        send=at_start("Winter temperatures dropped rapidly","Winter temperatures dropped yesterday")
        for i,s in enumerate(["Winter","Winter temperatures","Winter temperatures dropped"]):
            self.assertFalse(send(s,3+.3*i).advanced)

    def test_duplicate_must_wait(self):
        text="相同句子不应该跳到错误位置"
        send=at_start(text,"再次回到正文",text)
        for i in range(1,len(text)+1):
            self.assertFalse(send(text[:i],3+.25*i).advanced)

    def test_homophone_conflict(self):
        send=at_start("今天谈生意","今天弹钢琴")
        self.assertFalse(send("今天",3).advanced)
        self.assertFalse(send("今天谈",3.3).advanced)

    def test_too_long_a_gap(self):
        send=at_start("Winter temperatures dropped rapidly")
        send("Winter",3)
        self.assertFalse(send("Winter temperatures dropped",5).advanced)

    def test_no_english_from_just_a_sound(self):
        send=at_start("How loud should we speak")
        for i,s in enumerate(["好","好老","好老呀","好老呀今天"]):
            self.assertFalse(send(s,3+.3*i).advanced)

    def test_foreign_sound_needs_next_two_characters(self):
        send=at_start("hello 你好世界")
        self.assertFalse(send("哈罗",3).advanced)
        self.assertFalse(send("哈罗你",3.3).advanced)
        self.assertEqual(send("哈罗你好",3.6).line,2)

    def test_foreign_sound_with_ambiguous_pair(self):
        send=at_start("hello 你好世界","另外你好朋友")
        send("哈罗",3)
        self.assertFalse(send("哈罗你好",3.3).advanced)

    def test_null_and_nonappend(self):
        send=at_start("Winter temperatures dropped rapidly")
        send("",3)
        send("Winter",3.3)
        self.assertFalse(send("其他内容 Winter temperatures dropped",3.6).advanced)

    def test_hint_has_no_phrase_or_order(self):
        self.assertEqual(bilingual_context(["我喜欢 weather forecast","coffee 今天"]),"coffee, forecast, weather")
        self.assertEqual(bilingual_context(["a long paragraph in English"]),"")

    def test_opening_immediately_after_progress_needs_more_support(self):
        t=RecoveryTracker(["欢迎参会","会议开始之前大家可以先阅读桌面上的文件资料",
                           "天气变化明显需要准备雨具"])
        t.feed("欢迎参会",.5)
        for i,end in enumerate((2,4,5)):
            p=t.feed("欢迎参会"+"天气变化明天冷"[:end],3+.3*i)
            self.assertFalse(p.advanced)

    def test_no_promotion_from_a_single_lookalike(self):
        send=at_start("hello 你好世界")
        self.assertFalse(send("哈罗你好",3).advanced)
        self.assertFalse(send("哈罗你好",3.3).advanced)
