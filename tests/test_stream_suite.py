# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from benchmarks.stream_suite import Trial, score, words
from benchmarks.stream_report import transitions, english_hits, replay_prompts
import numpy as np

class SuiteTests(unittest.TestCase):
    def test_preview_is_not_a_main_line_switch(self):
        events=[dict(index=i,onset=t,stop=t+.9) for t,i in enumerate([0,1,-1,2,3])]
        rows=[dict(at=t,prompt_line=i,peek_line=j) for t,i,j in
              [(.9,0,1),(1.5,1,None),(3.9,2,None),(4.51,3,None)]]
        self.assertEqual(transitions(dict(events=events,rows=rows)),
                         dict(main=0,visible=1,main500=1,total=2))

    def test_ordered_english_matches(self):
        self.assertEqual(english_hits("hello 你好 hello ABC","Hello ABC Hello"),(2,3))

    def test_helper_confirmation_must_be_recent(self):
        data=dict(sha="test",script=["欢迎大家","今天开会"],
                  events=[dict(index=0,onset=0,stop=.9),dict(index=1,onset=1,stop=3)])
        primary=dict(**data,rows=[dict(at=.9,line=0,offset=3,advanced=True,prompt_line=0,peek_line=1)])
        for at,expected in [(.1,0),(.8,1),(1.1,0)]:
            helper=dict(**data,rows=[dict(at=at,line=0,offset=4,advanced=True)])
            counts,_=replay_prompts(primary,helper)
            self.assertEqual(counts["main"],expected)
        self.assertEqual(primary["rows"][0]["prompt_line"],0)

    def test_english_chinese_units(self):
        self.assertEqual(words("这 是 Zoom，don't panic!"), ["这","是","zoom","don't","panic"])

    def test_no_future_samples(self):
        t=Trial(["你好"],np.arange(10),True)
        self.assertEqual(list(t.read(2,5)),[2,3,4])
        self.assertEqual(list(t.read(8,12)),[8,9,0,0])

    def test_deadline_and_return(self):
        data={"duration":8, "text":"今天开会 hello 明天休息",
              "events":[dict(onset=0.,stop=1.,ref="今天开会",index=0),
                        dict(onset=2.,stop=3.,ref="hello",index=-1),
                        dict(onset=4.,stop=5.,ref="明天休息",index=1)]}
        def move(t,i):
            return dict(at=t+.1,audio=t,advanced=True,line=i,offset=4,peek_line=None,prompt_line=1)
        data["rows"]=[move(.6,0),move(2.8,1),move(5.6,1)]
        m=score(data)
        self.assertEqual(m["located"],1)
        self.assertEqual(m["offscript"],1)
        self.assertIsNone(m["recovery"]["resume"])
        self.assertEqual(m["edits"],0)
        data["rows"][-1]=move(4.6,1)
        self.assertEqual(score(data)["recovery"]["resume"],700)
