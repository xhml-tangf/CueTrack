# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Incremental local alignment. Consumes whole, overlapping Whisper hypotheses."""
from dataclasses import dataclass
from functools import lru_cache
import re
import unicodedata

from rapidfuzz.distance import Levenshtein

DIGITS = str.maketrans("0123456789", "零一二三四五六七八九")
WORDS = re.compile(r"[\u3400-\u9fff]|[a-z]+(?:['’][a-z]+)?")
FILLERS = set("嗯呃啊唔")


@lru_cache(2048)
def units(text):
    raw = unicodedata.normalize("NFKC", text).lower().replace("’", "'").translate(DIGITS)
    tokens = WORDS.findall(raw)
    return tuple(t for t in tokens if t not in FILLERS)


@lru_cache(8192)
def sound(token):
    from pypinyin import lazy_pinyin
    return lazy_pinyin(token)[0] if len(token) == 1 else token


@lru_cache(65536)
def similarity(a, b):
    if a == b:
        return 1.0
    x, y = sound(a), sound(b)
    if x == y:
        return 0.90
    if min(len(x), len(y)) >= 3 and Levenshtein.distance(x, y, score_cutoff=1) == 1:
        return 0.35
    return -0.85


@dataclass(frozen=True)
class Position:
    line: int
    offset: int
    prompt_line: int
    status: str
    advanced: bool
    peek_line: int | None = None


class Tracker:
    def __init__(self, script, phonetic=True):
        self.lines = [units(s) for s in script]
        self.tokens = []
        self.address = []
        self.phonetic = phonetic
        self.index = {}
        for line, words in enumerate(self.lines):
            for i, word in enumerate(words):
                key = sound(word) if phonetic else word
                self.index.setdefault(key, []).append(len(self.tokens))
                self.tokens.append(word)
                self.address.append((line, i+1))
        self.cursor = -1
        self.last_move = None
        self.pending = None
        self.last_time = -1

    def _score(self, heard, end):
        # Local alignment ending on the last heard token. Free leading context,
        # penalized insertions/deletions. Include supporting matches in the score.
        start = max(0, end-len(heard)-3)
        target = self.tokens[start:end+1]
        row = [(0.0, 0)] * (len(target)+1)
        for a in heard:
            new = [(0.0, 0)]
            for j, b in enumerate(target, 1):
                weight = similarity(a, b) if self.phonetic else (1.0 if a == b else -0.85)
                prev, count = row[j-1]
                new.append(max((0.0, 0), (prev+weight, count+int(weight >= .9)),
                               (row[j][0]-.68, row[j][1]), (new[-1][0]-.68, new[-1][1])))
            row = new
        return row[-1]

    def _locate(self, heard, lost):
        if len(heard) < 2:
            return None
        key = sound(heard[-1]) if self.phonetic else heard[-1]
        candidates = []
        for end in self.index.get(key, ()):
            distance = end-self.cursor
            remote = distance < -3 or distance > 18
            if remote and not lost and abs(distance) > 80:
                continue
            # An already-read prefix cannot justify crossing an unrelated phrase.
            # Require another fresh sound close to the proposed destination.
            if distance > 2 and not any(
                (similarity(a, b) >= .9 if self.phonetic else a == b)
                for a in heard[-4:-1]
                for b in self.tokens[max(end-3, self.cursor+1):end]
            ):
                continue
            score, hits = self._score(heard, end)
            if remote:
                if hits < 3 or score < 2.65:
                    continue
            elif hits < 2 or score < 1.72:
                continue
            penalty = min(abs(distance-1)*.05, 1.0)
            candidates.append((score-penalty, end, remote, hits))
        if not candidates:
            return None
        candidates.sort(reverse=True)
        score, end, remote, hits = candidates[0]
        if remote and len(candidates) > 1 and score-candidates[1][0] < .65:
            return None
        if end < self.cursor and not remote:
            return None
        if end > self.cursor+6 and hits < 3:
            return None
        return end, remote, hits

    def _confirm_jump(self, prior, end, now, hits, lost):
        return (prior and .10 <= now-prior[1] < 1.3
                and 0 <= end-prior[0] <= 6
                and (end > prior[0] or (lost and min(prior[2], hits) >= 4)))

    def feed(self, text, now):
        if now < self.last_time:
            raise ValueError("Results must arrive in time order")
        self.last_time = now
        lost = self.last_move is None or now-self.last_move > 1.6
        heard = units(text)[-16:]
        candidate = self._locate(heard, lost)
        # A clipped last syllable can invalidate an otherwise unique phrase.
        # Only search a shorter tail while stationary, never "read" the clipped word.
        if lost and len(heard) >= 4 and (not candidate or candidate[0] == self.cursor):
            for trim in (1, 2):
                alternative = self._locate(heard[:-trim], lost)
                if alternative and alternative[0] != self.cursor and alternative[2] >= 3:
                    candidate = alternative
                    break
        moved = False
        if candidate:
            end, remote, hits = candidate
            if remote:
                # A second consistent window is required for jumps and rereads.
                prior = self.pending
                self.pending = (end, now, hits)
                confirmed = self._confirm_jump(prior,end,now,hits,lost)
            else:
                confirmed = True
            if confirmed and end != self.cursor:
                self.cursor = end
                self.last_move = now
                self.pending = None
                moved = True
                lost = False
        return self._position(moved, lost)

    def _position(self, moved, lost):
        line, offset = self.address[self.cursor] if self.cursor >= 0 else (-1, 0)
        # A display can show the next sentence as soon as the current one ends.
        # Preview never commits progress or changes the search origin.
        prompt = max(0, line)
        peek = None
        if line >= 0 and line+1 < len(self.lines):
            remaining = len(self.lines[line])-offset
            if remaining == 0:
                prompt += 1
            elif remaining <= 3 and offset >= 3:
                # Allow an extra line to appear without hiding unread words.
                peek = line+1
        return Position(line, offset, prompt, "hold" if lost else "tracking", moved, peek)
