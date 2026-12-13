# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Low-latency re-entry for stable bilingual ASR. No reference audio or clock labels."""
from collections import Counter, defaultdict
from functools import lru_cache
import re
from pypinyin import lazy_pinyin
from cuetrack.alignment.script_tracker import ScriptTracker, phones
from cuetrack.alignment.tracker import units, sound


def bilingual_context(script):
    """Bounded vocabulary hint, never include line order, Chinese text or whole phrases."""
    toks=units(" ".join(script))
    if not any(not w.isascii() for w in toks):return ""
    english={w for w in toks if w.isascii() and 3<=len(w)<=24}
    return ", ".join(sorted(english)[:40])


# Consonant families and vowel classes for English heard as Mandarin syllables.
# Never used as a stand-alone match. Require two subsequent literal Han characters.
GROUPS=("dt","bp","gk","jqx","szc","fv","lr","mn","h","w","y")

def family(c):
    return next((s[0] for s in GROUPS if c in s),c)


@lru_cache(maxsize=4096)
def mandarin_key(ch):
    p=sound(ch)
    m=re.fullmatch(r"(zh|ch|sh|[bpmfdtnlgkhjqxrzcswy]?)([aeiouv]+)(n|ng)?",p)
    if not m:return None
    onset,vowel,nasal=m.groups()
    if len(vowel)>1 and vowel[0] in "iuv":vowel=vowel[1:]
    return (family(onset[:1] or "-"),vowel[0],bool(nasal))


def english_keys(word):
    vowels={"AA":"a","AE":"a","AH":"a","AY":"a","AW":"a","AO":"o","OW":"o",
            "OY":"o","UW":"u","UH":"u","IH":"i","IY":"i","EH":"e","EY":"e","ER":"e"}
    initials={"SH":"x","CH":"q","JH":"j","ZH":"x","TH":"t","DH":"d","HH":"h"}
    for pron in phones(word):
        key=[]
        consonants=[]
        for ph in pron:
            if ph not in vowels:
                consonants.append(ph)
                continue
            if key and not consonants:continue
            c=consonants[0] if consonants else "-"
            key.append((family(initials.get(c,c[0].lower())),vowels[ph],False))
            consonants=[]
        if 2<=len(key)<=4:
            if consonants and consonants[-1] in ("N","NG"):
                key[-1]=(*key[-1][:2],True)
            yield tuple(key)


class RecoveryTracker(ScriptTracker):
    def __init__(self,script):
        super().__init__(script)
        self._counts=Counter()
        self._anchors=set()
        self._last_change=None
        self._at_progress=0
        self._start_evidence=False
        self._foreign=defaultdict(set)
        self._duplicates=Counter(tuple(map(sound,line)) for line in self.lines)
        for line in self.lines:
            key=tuple(map(sound,line))
            # A polyphonic character can have a different reading in its phrase.
            # Count both possibilities, at most once per position.
            contextual=list(key)
            for m in re.finditer(r"[\u3400-\u9fff]+","".join(w if not w.isascii() else " " for w in line)):
                contextual[m.start():m.end()]=lazy_pinyin(m.group())
            for n in (3,4,5):
                for i in range(len(line)-n+1):
                    self._counts.update({key[i:i+n],tuple(contextual[i:i+n])})
        # A prefix shared with the body of another line is ambiguous as well.
        for i,line in enumerate(self.lines):
            if (len(line)>=3 and line[0].isascii() and len(line[0])>=4
                    and not any(w.isascii() for w in line[1:3])):
                for key in english_keys(line[0]):
                    self._foreign[line[1:3]].add((key,i))
            for start in range(3):
                for n in range(3,min(5,len(line)-start)+1):
                    phrase=line[start:start+n]
                    if start and not (any(not w.isascii() for w in phrase) and
                                      sum(w.isascii() and len(w)>=4 for w in phrase)>=2):
                        continue
                    if len(set(phrase))>=3 and self._counts[tuple(map(sound,phrase))]==1:
                        self._anchors.add((i,start+n,n))

    def _bilingual_start(self,heard):
        if (not self._with_new or self._delta not in (1,2) or self._gap is None
                or not .1<=self._gap<1.0 or len(heard)<4):
            return None
        pairs=heard[-2:]
        opts=self._foreign.get(pairs)
        if not opts or len(self.pairs.get(tuple(map(sound,pairs)),()))!=1:return None
        for key,line in opts:
            start=len(heard)-len(key)-2
            if start<0:continue
            syllables=heard[start:-2]
            if any(w.isascii() for w in syllables):continue
            if tuple(map(mandarin_key,syllables))!=key:continue
            end=self.pairs[tuple(map(sound,pairs))][0]
            if self.address[end]==(line,3) and (end>self.cursor or end<self.cursor-3):
                # One update heard a foreign word, the next supported it in Chinese.
                self._reason="bilingual_prefix"
                self._start_evidence=True
                return end,True,3
        return None

    def _shared(self,end):
        i,n=self.address[end]
        return 3<=n<=5 and self._counts[tuple(map(sound,self.lines[i][:n]))]>1

    def _locate(self,heard,lost):
        candidate=super()._locate(heard,lost)
        if lost and len(heard)==len(self._current) and (not candidate or candidate[2]<3):
            cross=self._bilingual_start(heard)
            if cross:return cross
        if candidate is None:return None
        end,remote,hits=candidate
        line,n=self.address[end]
        current=self.address[self.cursor][0] if self.cursor>=0 else -1
        # A few on-script words immediately after progress can equally be the
        # beginning of an aside. Without a preceding stretch of unmatched
        # speech, require continuation beyond the opening before a distant jump.
        trimmed=len(self._current)-len(heard)
        # Never reconfirm using an old suffix after discarding all new words.
        if remote and trimmed:
            if trimmed>=self._delta or n<=5:return None
            # Trimming gives the aligner extra freedom. Require a literal
            # anchor in the retained portion, not a string of near-sounds.
            target=self.lines[line][max(0,n-8):n]
            if not any(target[j:j+3]==heard[k:k+3]
                       for j in range(len(target)-2)
                       for k in range(max(0,len(heard)-8),len(heard)-2)):
                return None
        if (remote and current>=0 and line!=current and n<=5 and
                self._unmatched-trimmed<=n+1):
            return None
        if (line!=current and line!=current+1 and
                self._duplicates[tuple(map(sound,self.lines[line]))]>1):
            return None
        if lost and line!=current and not remote and current>=0:
            # Alignment scores may include the end of a previously read line.
            # After an aside, require adjacent evidence *inside* the new line.
            if n<2 or tuple(map(sound,heard[-2:]))!=tuple(map(sound,self.lines[line][n-2:n])):
                return None
        # Do not let distance break ties between repeated openings.
        if remote and self._shared(end):return None
        if (remote and lost and self._with_new and len(heard)==len(self._current)
                and hits>=3 and self._gap is not None and .10<=self._gap<1.15
                and any((line,n,length) in self._anchors and 0<self._delta<length and
                        tuple(heard[-length:])==self.lines[line][n-length:n]
                        for length in (3,4,5))):
            # A short first update alone cannot move the cursor. A second,
            # independent extension has now completed a unique verbatim prefix.
            self._start_evidence=True
        return candidate

    def _confirm_jump(self,prior,end,now,hits,lost):
        if self._start_evidence:
            self._reason=self._reason or "split_prefix"
            return True
        return super()._confirm_jump(prior,end,now,hits,lost)

    def feed(self,text,now):
        raw=units(text)
        if len(raw)<self._at_progress:self._at_progress=0
        self._unmatched=len(raw)-self._at_progress
        self._start_evidence=False
        self._delta=len(raw)-len(self._previous)
        self._gap=None if self._last_change is None else now-self._last_change
        self._with_new=(self._delta>0 and raw[:len(self._previous)]==self._previous)
        pos=super().feed(text,now)
        if pos.advanced:self._at_progress=len(raw)
        if self._fresh:self._last_change=now
        return pos
