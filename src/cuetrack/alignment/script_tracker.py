# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Script-aware alignment for append-only, stable R2T2 hypotheses."""
from functools import lru_cache
import re
from rapidfuzz.distance import Levenshtein
from cuetrack.alignment.tracker import Tracker, units, sound, similarity

@lru_cache(maxsize=1)
def dictionary():
    import cmudict
    return cmudict.dict()


@lru_cache(maxsize=8192)
def phones(word):
    if not word.isascii():
        return ()
    return tuple(tuple(p.rstrip("012") for p in variant)
                 for variant in dictionary().get(word,()))


@lru_cache(maxsize=8192)
def skeleton(word):
    return re.sub("[aeiouy']", "",word.lower())


@lru_cache(maxsize=8192)
def mandarin(word):
    p=sound(word)
    return re.sub("ng$","n",re.sub("^(z|c|s)h",r"\1",p))


@lru_cache(maxsize=8192)
def transliterations(word):
    # Only three or more successive syllable onsets can support a transliteration.
    variants=set()
    for pronunciation in phones(word):
        seq=[]
        for phone in pronunciation:
            if phone[0] in "AEIOU":
                if not seq:seq.append("_")
            else:
                seq.append(dict(TH="d",DH="d",SH="s",CH="c",ZH="z",JH="j",
                                V="w",R="l").get(phone,phone[0].lower()))
        if 3<=len(seq)<=5:variants.add(tuple(seq))
    return variants


def near_token(heard,end,tokens):
    word=tokens[end]
    def anchored(n):
        return (len(heard)>=n+2 and all(similarity(a,b)>=.9 for a,b in
                zip(heard[-n-2:-n],tokens[end-2:end])))
    if anchored(1) and related(heard[-1],word):return True
    if word.isascii() and not heard[-1].isascii():
        for variant in transliterations(word):
            n=len(variant)
            if not anchored(n) or any(w.isascii() for w in heard[-n:]):continue
            initials=tuple(re.sub("^[aeiou]","_",sound(w)[0]) for w in heard[-n:])
            if initials==variant:return True
    return False


@lru_cache(maxsize=32768)
def related(heard,written):
    """Weak evidence only. Never used alone for a jump."""
    if similarity(heard,written)>=.9:return False
    if heard.isascii()!=written.isascii():return False
    if not heard.isascii():
        return mandarin(heard)==mandarin(written)
    if len(written)<3:return False
    x,y=skeleton(heard),skeleton(written)
    if len(x)>=3 and len(y)>=3 and x[0]==y[0]:
        if Levenshtein.distance(x,y,score_cutoff=1)<=1:return True
        # Abbreviated consonants in the right order, with limited omissions.
        if len(x)<=len(y)<=len(x)+2:
            it=iter(y)
            if all(ch in it for ch in x):return True
    for a in phones(heard):
        for b in phones(written):
            if a==b or (min(len(a),len(b))>=4 and a[0]==b[0] and
                        Levenshtein.distance(a,b,score_cutoff=1)<=1):
                return True
    return False


class ScriptTracker(Tracker):
    """Keeps original addresses. Only committed, newly heard words can confirm a jump."""
    def __init__(self,script):
        super().__init__(script)
        self.pairs={}
        self.initialisms=set()
        self.actions=[]
        self._previous=()
        self._reason=None
        for text in script:
            self.initialisms.update(w.lower() for w in re.findall(r"(?<![A-Za-z])[A-Z]{2,6}(?![A-Za-z])",text)
                                    if not phones(w.lower()) or not text.isupper())
        for i,token in enumerate(self.tokens):
            if token.isascii():phones(token)
            if i and self.address[i-1][0]==self.address[i][0]:
                key=(sound(self.tokens[i-1]),sound(token))
                self.pairs.setdefault(key,[]).append(i)

    def _locate(self,heard,lost):
        # Base class also tries trimmed tails. A stale tail may not confirm a jump.
        if not self._fresh or len(heard)<2:return None
        normal=super()._locate(heard,lost)
        if normal and normal[0]!=self.cursor:
            return normal
        if len(heard)==len(self._current):
            if self.cursor>=0 and not lost:
                for end in range(self.cursor+1,min(len(self.tokens),self.cursor+7)):
                    if self.address[end][1]<3 or len(heard)<3:continue
                    if near_token(heard,end,self.tokens):
                        self._reason="local_phone"
                        return end,False,2
            if lost:
                # Start a provisional global search on a unique pair. A new, longer
                # hypothesis must still pass the normal remote confirmation gate.
                ends=self.pairs.get((sound(heard[-2]),sound(heard[-1])),[])
                # A weak old guess must not block a more recent unique suffix.
                # Two words can replace the guess but can never confirm it.
                if len(ends)==1:
                    end=ends[0]
                    if end-self.cursor>18 or end-self.cursor < -3:
                        return end,True,2
            if not lost and len(heard)>=4:
                clipped=super()._locate(heard[:-1],False)
                if clipped and not clipped[1] and self.cursor<clipped[0]<=self.cursor+5 and clipped[2]>=3:
                    self._reason="supported_prefix"
                    return clipped
        return normal

    def _confirm_jump(self,prior,end,now,hits,lost):
        # Only a new matching suffix may validate a tentative position.
        return bool(prior and .10<=now-prior[1]<1.3 and
                    0<end-prior[0]<=6 and hits>=3 and
                    self.address[prior[0]][0]==self.address[end][0])

    def feed(self,text,now):
        raw=units(text)
        # Only collapse letter sequences that occur as an acronym in this script.
        if self.initialisms:
            out=[]
            i=0
            while i<len(raw):
                n=1
                if len(raw[i])==1 and raw[i].isascii():
                    for k in range(min(6,len(raw)-i),1,-1):
                        word="".join(raw[i:i+k])
                        if len(word)==k and word in self.initialisms:
                            n=k
                            break
                out.append("".join(raw[i:i+n]))
                i+=n
            raw=tuple(out)
        self._fresh=raw!=self._previous
        self._current=raw[-16:]
        self._reason=None
        previous=self.pending
        if previous and now-previous[1]>=1.3:
            self.pending=None
        if previous and self._fresh:
            # A repeated or truncated window cannot confirm an earlier jump.
            if len(raw)<=len(self._previous) or raw[:len(self._previous)]!=self._previous:
                self.pending=None
        pos=super().feed(" ".join(self._current),now)
        if pos.advanced and (self._reason or (previous and previous[2]==2)):
            self.actions.append(dict(at=now,kind=self._reason or "unique_pair",
                                     line=pos.line,offset=pos.offset))
        self._previous=raw
        return pos
