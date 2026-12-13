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
# Require either two subsequent literal Han characters or an audio cross-check.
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


def english_keys(word, minimum=2):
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
        if minimum<=len(key)<=4:
            if consonants and consonants[-1] in ("N","NG"):
                key[-1]=(*key[-1][:2],True)
            yield tuple(key)


@lru_cache(maxsize=4096)
def _syllables(word):
    if not word.isascii():
        key = mandarin_key(word)
        return (key,) if key else ()
    return tuple({k[0] for k in english_keys(word, 1) if len(k)==1})


class RecoveryTracker(ScriptTracker):
    def __init__(self,script):
        super().__init__(script)
        self._counts=Counter()
        self._anchors=set()
        self._last_change=None
        self._at_progress=0
        self._lost_boundary=False
        self._start_evidence=False
        self._foreign=defaultdict(set)
        self.vocabulary=bilingual_context(script)
        self._openings={}
        self._spoken_pairs=defaultdict(set)
        self._starts=[]
        base=0
        for i,words in enumerate(self.lines):
            self._starts.append(base)
            base+=len(words)
            if not self.vocabulary:continue
            for j,(a,b) in enumerate(zip(words,words[1:])):
                for first in _syllables(a):
                    for second in _syllables(b):
                        self._spoken_pairs[first,second].add((i,j))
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
                        if not start and not self._ambiguous_switch(i,n):
                            self._openings[phrase]=i

    def _ambiguous_switch(self, line, n):
        # ASR may translate only the leading word. A bilingual opening
        # then looks unique even though the English pair occurs elsewhere.
        if n not in (3,4):return False
        head=self.lines[line][:n]
        return (all(not w.isascii() for w in head[:-2])
                and all(w.isascii() for w in head[-2:])
                and len(self.pairs.get(head[-2:],()))>1)

    def checkpoint(self):
        """Record only the last transcript boundary after several unmatched words."""
        if self.cursor < 0 or len(self._previous)-self._at_progress < 3:
            return None
        return self._previous

    def rollover(self):
        """A scheduled ASR reset clears hypotheses, not the script position."""
        self._lost_boundary = self.checkpoint() is not None
        self._previous = ()
        self._at_progress = 0
        self._last_change = None
        self.pending = None

    def opening(self, checkpoint):
        """A proposal alone cannot move the cursor, even for an exact prefix."""
        if not self._with_new or self._previous[:len(checkpoint)] != checkpoint:
            return None
        tail = self._previous[len(checkpoint):]
        if len(tail)<2 or self._at_progress>len(checkpoint):
            return None
        current = self.address[self.cursor][0]
        for n in range(min(5,len(tail)),2,-1):
            line = self._openings.get(tail[-n:])
            if line is not None and line != current:
                if n==3 and not any(w.isascii() for w in tail[-n:]):continue
                return line,n

        # A recognisable start followed by a garbled ending. Require the
        # short decode to supply the missing part of the unique opening.
        if 4 <= len(tail) <= 6:
            line = self._openings.get(tail[:3])
            if line is not None and line!=current and len(self.lines[line])>=4:
                n=min(5,len(tail),len(self.lines[line]))
                if self.lines[line][:n] in self._openings:
                    return line,n

        # English onset misheard, but the continuation is unique. Require
        # a new update and a verbatim second pass including the first word.
        if len(tail)==3 and self._delta<3 and all(w.isascii() for w in tail):
            ends=self.pairs.get(tail[-2:],())
            if len(ends)==1:
                line,n=self.address[ends[0]]
                first=self.lines[line][0]
                if (line!=current and n==3 and self.lines[line][:3] in self._openings
                        and len(first)>=3 and first[:1]==tail[0][:1] and len(tail[-1])>=4):
                    return line,n

        # A unique English term following Mandarin is useful only if both
        # passes agree on its position and surrounding Chinese characters.
        if (len(tail) in (4,5) and 0<self._delta<len(tail) and self._mixed_anchor(tail)):
            line,n=self.address[self.index[tail[-1]][0]]
            if line!=current and n==len(tail) and self.lines[line][:n] in self._openings:
                return line,n

        # Two English words can surface as a pair of Mandarin syllables.
        # Reject a pair shared even with the middle of a different sentence.
        if not self.vocabulary or len(tail)>3 or any(w.isascii() for w in tail[-2:]):
            return None
        matches = self._spoken_pairs.get(tuple(map(mandarin_key,tail[-2:])))
        if not matches or len(matches)!=1:
            return None
        line,start = next(iter(matches))
        a,b = self.lines[line][:2]
        if (start==0 and line!=current and a.isascii() and b.isascii()
                and len(a)>=3 and len(b)>=4 and a!=b
                and a not in self.initialisms and b not in self.initialisms):
            return line,2
        return None

    def _mixed_anchor(self, words):
        term=words[-1]
        if (not term.isascii() or len(term)<5 or term in self.initialisms
                or len(self.index.get(term,()))!=1 or any(w.isascii() for w in words[:-1])):
            return False
        line,n=self.address[self.index[term][0]]
        target=self.lines[line][:n]
        return (n==len(words) and words[0]==target[0]
                and any(a==b and a!=words[0] for a,b in zip(words[1:-1],target[1:-1])))

    def confirm_opening(self, line, count, text, now):
        """Only the independently decoded phrase may confirm the proposed line."""
        heard = units(text)
        target = self.lines[line][:count]
        if len(heard)<count or len(heard)>count+1:
            return None
        if count==2:
            # A bilingual hint can bias ASR. Require the actual English word,
            # plus the first word or the identical Han sound from the live pass.
            if heard[-1]!=target[1] or heard[-2] not in (target[0],self._previous[-2]):
                return None
        elif heard[-count:]!=target:
            live=self._previous[-count:]
            if (len(heard)!=count or heard[-1]!=target[-1] or live[-1]!=target[-1]
                    or not self._mixed_anchor(live) or not self._mixed_anchor(heard)
                    or not any(a==b==c and a!=target[0] for a,b,c in
                               zip(live[1:-1],heard[1:-1],target[1:-1]))):
                return None
        self.cursor=self._starts[line]+count-1
        self.last_move=now
        self.pending=None
        self._at_progress=len(self._previous)
        self._lost_boundary=False
        self._reason="verified_opening"
        return self._position(True, False)

    def _bilingual_start(self,heard):
        if (not self._with_new or self._delta not in (1,2,3) or self._gap is None
                or not .1<=self._gap<1.0 or len(heard)<3):
            return None
        pairs=heard[-2:]
        opts=self._foreign.get(pairs)
        if not opts or len(self.pairs.get(tuple(map(sound,pairs)),()))!=1:return None
        for key,line in opts:
            # Some English spellings share all phonemes (e.g. OK and okay).
            # Both Han characters must follow a separately heard English word.
            if heard[-3].isascii() and self._delta<=2:
                if (heard[-3] in self.initialisms or self.lines[line][0] in self.initialisms
                        or not set(phones(heard[-3])).intersection(phones(self.lines[line][0]))):
                    continue
            else:
                start=len(heard)-len(key)-2
                # A decoder update can contain the last syllable AND both Han
                # characters. At least one syllable must predate this update.
                if start<0 or self._delta>=len(key)+2:continue
                syllables=heard[start:-2]
                if any(w.isascii() for w in syllables):continue
                if tuple(map(mandarin_key,syllables))!=key:continue
            if self._delta==3 and self._unmatched<len(key)+5:continue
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
        if current>=0 and line!=current:
            if not remote and self._unmatched-trimmed>=n+2 and (n<=2 or n>5):
                # After several unrelated words, a short homophone or a
                # common pair inside the next line is not enough to move.
                width=min(n,4)
                if heard[-width:]!=self.lines[line][n-width:n]:
                    return None
            # Do not carry the previous line's score across unrelated words
            # to claim a lone word at the start of the next line.
            if (n==1 and self._unmatched-trimmed>=2
                    and len(heard)>1 and sound(heard[-2])!=sound(self.tokens[end-1])):
                return None
            # Remote pairs only reserve a candidate. A short intervening
            # line can put the same destination inside the local window,
            # where two words would otherwise commit a jump immediately.
            if line!=current+1 and n<=3 and ((not remote and n<3)
                    or len(set(self.lines[line][:n]))<n):
                return None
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
                self._unmatched-trimmed<=n+1 and not (
                    self._lost_boundary and n==5 and lost and self._with_new
                    and 0<self._delta<n and heard==self.lines[line][:n]
                    and self._openings.get(heard)==line)):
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
        if remote and (self._shared(end) or self._ambiguous_switch(line,n)):return None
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
        if pos.advanced:
            self._at_progress=len(raw)
            self._lost_boundary=False
        if self._fresh:self._last_change=now
        return pos
