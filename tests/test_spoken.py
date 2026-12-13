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

    def test_possessive_acronym(self):
        for written in ("AABTC’s", "AABTC's"):
            self.matched(written, [
                "A-A-B-T-C-S", "aabtcs", "A A B T C S", "AA BT C's", "AABTC's",
                "ay ay bee tee see ess", "double A B T C S", "A A B T C ess",
            ])
        self.assertEqual(units("Taylor led AABTC’s"), units("Taylor led AABTC's"))
        self.assertEqual(word_spans("Taylor led AABTC’s")[2], (11, 18))

    def test_partial_and_wrong_possessive(self):
        for wrong in ("A A B T C", "A A B T B S", "AABTCSB", "A B T C S"):
            t=SpokenTracker(["Taylor led AABTC’s", "Next sentence"])
            self.assertEqual(t.feed("Taylor led", .5).offset, 2)
            self.assertFalse(t.feed("Taylor led "+wrong, 1.7).advanced)

    def test_mixed_years(self):
        self.matched("between 2016 and 2026.", [
            "between twenty sixteen and twenty twenty-six",
            "between 20 sixteen and twenty 26",
            "between twenty 16 and 20 twenty six",
            "between 2016 and twenty twenty 6",
            "between 2016 and 20 20 6",
            "between 2016 and 2020 6",
            "between 2016 and twenty 20 6",
            "between 201 six and 202 six",
            "between two oh 16 and two zero 2 six",
            "between 2000 16 and 2000 26",
            "between two thousand sixteen and two thousand and twenty six",
            "between 2000 and 16 and 2000 and 20 6",
        ])
        self.matched("In 1999", ["in nineteen ninety nine", "in 19 ninety 9"])
        self.matched("In 2005", ["in twenty oh five", "in twenty zero 5", "in two thousand five"])

    def test_ordinal_in_month_only(self):
        self.matched("collected on September 5.", [
            "collected on September fifth", "collected on September the fifth",
            "collected on the fifth of September", "collected on September 5th",
            "collected on September five", "collected on Sept fifth",
        ])
        self.matched("on March 21", ["on march twenty-first", "on March 21st"])
        self.matched("on July 31st", ["on july thirty first", "on july 31"])
        f=Forms(["September 5","Some other 5"])
        self.assertEqual(f.normalize_text("the fifth item"), units("the fifth item"))
        self.assertEqual(f.normalize_text("August fifth"), units("August fifth"))

    def test_year_finishes_after_committed_partial_digits(self):
        t=SpokenTracker(["Between 2016 and 2026.", "Next sentence."])
        self.assertEqual(t.feed("between 2016 and 202", 1.).offset, 9)
        pos=t.feed("between 2016 and 202 six", 1.32)
        self.assertEqual((pos.offset,pos.prompt_line), (10,1))

    def test_wrong_month_date_and_year(self):
        for line,wrong in [
            ("collected on September 5","collected on August 5"),
            ("collected on September 5","collected on September sixth"),
            ("collected on September 5","collected on September fifteenth"),
            ("collected on September 5","collected on September 25th"),
            ("between 2016 and 2026","between 2016 and 2025"),
            ("between 2016 and 2026","between 2016 and 20206"),
            ("between 2016 and 2026","between 2016 and twenty sixteen"),
        ]:
            with self.subTest(wrong=wrong):
                t=SpokenTracker([line, "Next sentence"])
                for n in range(1,len(wrong.split())+1):
                    pos=t.feed(" ".join(wrong.split()[:n]), n*.32)
                    self.assertEqual(pos.prompt_line, 0)

    def test_streamed_english_forms_preserve_word_positions(self):
        t=SpokenTracker(["Taylor led AABTC’s city office.", "Between 2016 and 2026.",
                         "Collected on September 5.", "Next question."])
        speech=""
        for i,(part,expected) in enumerate([
            ("Taylor led", (0,2,0)), ("A A B", (0,2,0)), ("T C", (0,2,0)),
            ("S", (0,3,0)), ("city office", (0,5,1)),
            ("between twenty 16", (1,5,1)), ("and 20", (1,8,1)),
            ("twenty six", (1,10,2)), ("collected on September", (2,3,2)),
            ("the fifth", (2,4,3)), ("next question", (3,2,3)),
        ]):
            speech+=" "+part
            pos=t.feed(speech, (i+1)*.32)
            self.assertEqual((pos.line,pos.offset,pos.prompt_line), expected, part)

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
