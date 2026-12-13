# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from cuetrack.ui.overlay_rows import word_spans
from cuetrack.alignment.spoken_tracker import SpokenTracker
from cuetrack.alignment.spoken_forms import Forms
from cuetrack.alignment.tracker import units


class SpokenTests(unittest.TestCase):
    def matched(self,line,forms):
        for speech in forms:
            with self.subTest(line=line,spoken=speech):
                t=SpokenTracker([line,"下一句"])
                p=t.feed(speech,1)
                self.assertEqual((p.line,p.offset,p.prompt_line),(0,len(units(line)),1))
                self.assertEqual(p.offset,len(word_spans(line)))
                self.assertFalse(t.feed(speech,1.4).advanced)

    def test_acronym(self):
        self.matched("公司名为 TSPK",["公司名为 "+s for s in
            ["T S P K","TSP K","TS PK","T. S. P. K.","tee ess pee kay","提艾斯皮凯","T 艾斯 P K","TSPK"]])
        self.matched("TSPK",["T S PK","TSPK"])
        self.matched("英文简称是 GPU",["英文简称是 G PU","英文简称是 G P U"])

    def test_number(self):
        self.matched("本月 125",["本月一百二十五","本月一二五","本月125"])
        self.matched("有 2,500 人",["有两千五百人","有二千五百人","有2500人"])
        self.matched("Year 2026",["year twenty twenty six","year two thousand and twenty six","year 2026"])
        self.matched("增长12.5%",["增长百分之十二点五","增长12.5%","增长百分之12点5"])
        self.matched("up 12.5%",["up twelve point five percent","up 12.5 percent"])
        self.matched("value 3.14",["value three point one four","value 3.14"])
        self.matched("编号 0015",["编号零零幺五","编号零零一五"])
        self.matched("Total 105",["total one hundred and five","total one hundred five"])
        self.matched("编号 ５",["编号五","编号5"])
        self.matched("125",["one hundred and twenty five","一百二十五","100 and 25","100 and twenty five","100 and 20 5"])

    def test_date_and_amount(self):
        self.matched("今天是2026年12月13日",["今天是二零二六年十二月十三日"])
        self.matched("营收达到10亿元",["营收达到十亿元"])
        self.matched("营业额为1234.56",["营业额为一千二百三十四点五六"])
        self.matched("0.75",["零点七五","zero point seven five"])

    def test_streamed(self):
        t=SpokenTracker(["今天的公司是 TSPK","增长了 125"])
        for i,s in enumerate(["今天的公司是"," T"," S"," P"," K","增长了","一百","二十","五"]):
            text=text+s if i else s
            pos=t.feed(text,i*.32)
            self.assertEqual(pos.prompt_line,int(i>=4))
        self.assertEqual(pos.offset,len(units("增长了125")))

    def test_no_unrelated_alias(self):
        f=Forms(["今天有100个订单","TSPK"])
        self.assertNotEqual(Forms(["125"]).normalize_text("100 and 205"),units("125"))
        self.assertEqual(f.normalize(units("TS PB 其他公司一百五十个")),units("TS PB 其他公司一百五十个"))
        self.assertEqual(f.normalize(units("今天我读的是 TSPB")),units("今天我读的是 TSPB"))
        self.assertEqual(f.normalize(units("meet me at twelve")),units("meet me at twelve"))

    def test_wrong_terms_do_not_finish(self):
        for script,wrong in [("公司名字是 TSPK","公司名字是 TSPB"),
                             ("公司名字是 TSPK","公司名字是 TS P"),
                             ("实际金额为 125","实际金额为135"),
                             ("编号123","编号4123"),
                             ("实际金额为 125","实际金额为一百二十六")]:
            with self.subTest(script=script,wrong=wrong):
                t=SpokenTracker([script,"下一句"])
                self.assertEqual(t.feed(wrong,1.).prompt_line,0)

    def test_no_remote_from_single_term(self):
        for line,spoken in [("TSPK","T S P K"),("7","seven")]:
            t=SpokenTracker(["开始第一段","中间有很多其他话题"*4,line])
            t.feed("开始第一段",.4)
            self.assertFalse(t.feed(spoken,3).advanced)
            self.assertFalse(t.feed(spoken,3.5).advanced)
