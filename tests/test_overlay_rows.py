# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from cuetrack.ui.overlay_rows import split_script, word_spans
from cuetrack.alignment.tracker import units
from cuetrack.storage.cue_library import Library,display_title


class ScriptTests(unittest.TestCase):
    def test_split_mixed(self):
        self.assertEqual(split_script("大家好！Today is day 1. Welcome.\n请看下一页。"),
                         ["大家好！","Today is day 1.","Welcome.","请看下一页。"])

    def test_keep_punctuation_and_quotes(self):
        self.assertEqual(split_script('他说：“开会了！”“真的吗？”\nWe saw 3.14. Yes?!'),
                         ['他说：“开会了！”','“真的吗？”','We saw 3.14.', 'Yes?!'])

    def test_position_matches_tracking_units(self):
        for text in ["嗯，今天用 Zoom 开会。", "How’s it going? Don't stop！", "２０２６年，开会啦！", "🚀用ＡＩ做个ﬂow"]:
            data=text.encode("utf-16-le")
            spans=word_spans(text)
            self.assertEqual(len(spans),len(units(text)))
            for (lo,hi),unit in zip(spans,units(text)):
                self.assertEqual(units(data[2*lo:2*hi].decode("utf-16-le")),(unit,))

    def test_utf16_offsets_and_fillers(self):
        self.assertEqual(word_spans("👓嗯，读 Zoom！"),((4,5),(6,10)))
        self.assertEqual(word_spans("嗯，啊。"),())
        self.assertEqual(word_spans("🇨🇳 AI ２０"),((5,7),(8,9),(9,10)))

    def test_title(self):
        self.assertEqual(display_title("", "\n  Hello\nother"), "Hello")
        self.assertEqual(display_title("Title", "Hello"), "Title")

    def test_long_pair(self):
        pair=["很长的句子，"*220+"没结束。", "We can read "*50+"everything!"]
        self.assertEqual(split_script("".join(pair)),pair)

    def test_store_across_launches(self):
        with TemporaryDirectory() as root:
            path=Path(root)/"scripts.sqlite3"
            db=Library(path)
            first=db.add("会议","原稿。")
            second=db.add("会议","不同的稿件。")
            db.save(first,"周会","第一句。下一句。",1)
            db.archive(second)
            db.close()
            db=Library(path)
            self.assertEqual([r["id"] for r in db.listing()],[first])
            self.assertEqual(db.listing(query="下一句")[0]["sentence"],1)
            self.assertEqual(db.listing(True)[0]["id"],second)
            db.archive(second,False)
            self.assertEqual(db.get(second)["body"],"不同的稿件。")
            db.close()
