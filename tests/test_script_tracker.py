# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from cuetrack.alignment.script_tracker import ScriptTracker,related
from experiments.paired_fusion import Fusion

class ScriptTests(unittest.TestCase):
    def test_local_sounds(self):
        self.assertTrue(related("right","write"))
        self.assertTrue(related("mpt","amplitude"))
        self.assertTrue(related("森","身"))
        self.assertFalse(related("budget","amplitude"))

    def test_clipped_term_with_context(self):
        t=ScriptTracker(["请留意这个 amplitude","下一句"])
        t.feed("请留意这个",1.)
        p=t.feed("请留意这个 mpt",1.3)
        self.assertEqual((p.offset,p.prompt_line),(6,1))
        self.assertFalse(t.feed("请留意这个 mpt",2).advanced)

    def test_transliteration(self):
        t=ScriptTracker(["大家讨论 Othello","下一句"])
        t.feed("大家讨论",1.)
        self.assertEqual(t.feed("大家讨论欧德洛",1.3).prompt_line,1)

    def test_letters(self):
        t=ScriptTracker(["打开GPU","第二句"])
        self.assertEqual(t.feed("打开 G P U",.6).prompt_line,1)

    def test_unanchored_approximation(self):
        t=ScriptTracker(["计算新的 amplitude","另一行"])
        t.feed("计算新的",.5)
        self.assertFalse(t.feed("我去找 mpt",.9).advanced)

    def test_stale_jump(self):
        t=ScriptTracker(["起点位置","第二句话"*8,"回到讨论时间"])
        t.feed("起点位置",.3)
        self.assertFalse(t.feed("回到讨论",3).advanced)
        self.assertFalse(t.feed("回到讨论",3.35).advanced)
        self.assertTrue(t.feed("回到讨论时间",3.7).advanced)

    def test_unique_pair_requires_corroboration(self):
        t=ScriptTracker(["早上好","第二句话"*8,"重新开始研究"])
        t.feed("早上好",.4)
        self.assertFalse(t.feed("重新",3).advanced)
        self.assertEqual(t.feed("重新开始",3.33).line,2)

    def test_provisional_guess_can_be_replaced(self):
        t=ScriptTracker(["早上好","第二句话"*8,"海边","树林里的鸟"])
        t.feed("早上好",.4)
        self.assertFalse(t.feed("海边",3).advanced)
        self.assertFalse(t.feed("海边树林",3.3).advanced)
        self.assertEqual(t.feed("海边树林里的",3.61).line,3)

    def test_hint_does_not_change_cursor(self):
        f=Fusion(["大家重新开始","阅读下一行"])
        p=f.update("r2","大家重新开",1,.9)
        self.assertEqual(p.prompt_line,0)
        p=f.update("small","大家重新开始",1.2,1.05)
        self.assertEqual((p.prompt_line,p.offset,p.advanced),(1,5,False))
        self.assertEqual(f.primary.cursor,4)

    def test_stale_small_rejected(self):
        f=Fusion(["大家重新开始","阅读下一行"])
        f.update("r2","大家重新开",1.9,1.8)
        p=f.update("small","大家重新开始",2,1.1)
        self.assertEqual(p.prompt_line,0)
        self.assertFalse(p.advanced)

    def test_takeover(self):
        f=Fusion(["大家重新开始","阅读下一行"])
        f.update("r2","大家重新开始",1,.9)
        p=f.update("small","阅读下一行",2.7,2.5)
        self.assertEqual((p.line,p.advanced),(1,True))
        self.assertFalse(f.update("r2","大家重新开始",2.8,2.6).advanced)
