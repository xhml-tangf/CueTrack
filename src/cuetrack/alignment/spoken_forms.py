# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Script-bound spoken variants. Keep the original document and its offsets intact."""
from functools import lru_cache
from itertools import product
import re
import unicodedata
from cuetrack.alignment.tracker import units, DIGITS

ONES="zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS="zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()
GROUPS=["","thousand","million","billion","trillion","quadrillion"]
ZH="零一二三四五六七八九"
AMOUNT=re.compile(r"(?<![0-9])(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?%?")
ACRONYM=re.compile(r"(?<![a-zA-Z])([A-Z]{2,10})(?:['’][sS])?(?![a-zA-Z])")
MONTHS="january february march april may june july august september october november december".split()
MONTH_NAMES={name:name for name in MONTHS}
MONTH_NAMES.update({name[:3]:name for name in MONTHS})
MONTH_NAMES["sept"]="september"
DAY=re.compile(r"(?<![a-z])([a-z]+)\.?\s+(0?[1-9]|[12]\d|3[01])(st|nd|rd|th)?\b",re.I)
ORDINALS=("zero first second third fourth fifth sixth seventh eighth ninth tenth eleventh "
          "twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth "
          "nineteenth twentieth").split()


def ordinal(day):
    if day<=20:return ORDINALS[day]
    if day==30:return "thirtieth"
    return TENS[day//10]+" "+ORDINALS[day%10]


def en_integer(n, use_and=False):
    if n<20:return ONES[n]
    if n<100:return TENS[n//10]+(" "+ONES[n%10] if n%10 else "")
    order=(len(str(n))-1)//3
    scale=1000**order if order else 100
    head,tail=divmod(n,scale)
    label=GROUPS[order] if order else "hundred"
    join=" and " if use_and and tail<100 else " "
    return en_integer(head,use_and)+" "+label+(join+en_integer(tail,use_and) if tail else "")


def zh_integer(n):
    if n==0:return "零"
    result=""
    gap=False
    for i in range((len(str(n))-1)//4,-1,-1):
        part=n//(10000**i)%10000
        if not part:
            gap=True
            continue
        if result and (gap or part<1000):result+="零"
        gap=False
        block=""
        for j in range(3,-1,-1):
            d=part//(10**j)%10
            if d:
                if gap and block:block+="零"
                block+=ZH[d]+"十百千"[j-1] if j else ZH[d]
                gap=False
            elif block:gap=True
        result+=block+("","万","亿","万亿","亿亿")[i]
        gap=False
    return result[1:] if result.startswith("一十") else result


def readings(digits):
    yield digits.translate(DIGITS)
    yield digits.translate(DIGITS).replace("一","幺")
    yield " ".join(ONES[int(d)] for d in digits)
    yield " ".join("oh" if d=="0" else ONES[int(d)] for d in digits)
    if len(digits)>16 or digits.startswith("0"):return
    n=int(digits)
    zh=zh_integer(n)
    yield zh
    yield re.sub("二(?=[百千万亿])","两",zh)
    yield en_integer(n)
    yield en_integer(n,True)
    # Mixed transcription convention: "one hundred and twenty five" -> "100 and 25".
    if n>=100 and n%100:
        high=n-n%100
        for a,b in ((str(high),str(n%100)),(str(high),en_integer(n%100)),(en_integer(high),str(n%100))):
            yield a+" and "+b
    if 100<=n<=9999 and n%100:
        yield en_integer(n//100)+(" oh " if n%100<10 else " ")+en_integer(n%100)


def number_variants(text):
    integral,_,fraction=text.rstrip("%").replace(",","").partition(".")
    if re.fullmatch(r"[12]\d{3}",text):
        yield from year_variants(int(text))
    for core in set(readings(integral)):
        if not fraction:
            yield core
            continue
        for decimal in (fraction.translate(DIGITS)," ".join(ONES[int(d)] for d in fraction)):
            for sep in ("点","point",""):
                yield " ".join([core,sep,decimal])


def year_variants(year):
    """ASR can switch between words and digits halfway through a year."""
    # The stream can commit a partial number before the last spoken digit.
    # Match the entire year, never a single detached digit by itself.
    parts=[(d,ONES[int(d)]) if d!="0" else ("0","zero","oh") for d in str(year)]
    for digits in product(*parts):
        yield " ".join(digits)
    century,tail=divmod(year,100)
    if not tail:
        yield en_integer(century)+" hundred"
        return
    endings={str(tail),en_integer(tail)}
    if tail>=20 and tail%10:
        endings.add(f"{tail-tail%10} {ONES[tail%10]}")
        endings.add(f"{TENS[tail//10]} {tail%10}")
    for end in endings:
        for head in (str(century),en_integer(century)):
            if tail<10:
                for zero in ("oh","zero","0"):
                    yield f"{head} {zero} {end}"
            else:
                yield f"{head} {end}"
        for head in (str(year-tail),en_integer(year-tail)):
            yield f"{head} and {end}"
            if not (head.isdigit() and end.isdigit()):
                yield f"{head} {end}"


# Only used to complete an entire abbreviation present in the current script.
LETTERS={
    "a":"ay aye 诶 欸 哎 艾 诶伊", "b":"bee 比 毕", "c":"see 西 希",
    "d":"dee 迪 弟","e":"ee 伊 衣","f":"ef eff 艾弗 埃夫",
    "g":"gee 吉","h":"aitch 艾尺","i":"eye 爱 艾","j":"jay 杰",
    "k":"kay 凯","l":"el ell 艾尔","m":"em 艾姆","n":"en 恩",
    "o":"oh 欧","p":"pee 皮 批 屁 匹","q":"cue 丘","r":"are 阿尔",
    "s":"ess es 艾斯 埃斯 爱斯 诶斯 艾丝 斯 丝","t":"tee tea 提 替 踢 梯 缇",
    "u":"you 优","v":"vee 维","w":"double-u 达不溜","x":"ex 艾克斯",
    "y":"why 歪","z":"zee zed 贼德",
}


@lru_cache(maxsize=26)
def spellings(letter):
    return tuple(units(w) for w in LETTERS[letter].split())


class Forms:
    def __init__(self,script):
        self.terms=set()
        self.numbers={}
        self.prefixes=set()
        self.trie={}
        self.numeric_ends={}
        self.date_ends={}
        self.year_splits={}
        self.suffixes=set()
        base=0
        for line in script:
            line=unicodedata.normalize("NFKC",line)
            # Uppercase LibriSpeech-style transcripts contain normal words.
            ordinary=line.isupper() and len(line.split())>1 and not any("\u3400"<=c<="\u9fff" for c in line)
            if ordinary:
                from cuetrack.alignment.script_tracker import phones
            self.terms.update(units(m[0])[0] for m in ACRONYM.finditer(line)
                              if not ordinary or not phones(m[1].lower()))
            for match in DAY.finditer(line):
                month=MONTH_NAMES.get(match[1].lower())
                if month:
                    self.add_date(month,int(match[2]),units(match[0]))
                    end=base+len(units(line[:match.end(2)]))-1
                    self.date_ends[end]=units(match[1]+" "+match[2])
            pos=0
            for m in AMOUNT.finditer(line):
                base+=len(units(line[pos:m.start()]))
                key=m[0]
                digits=units(key)
                base+=len(digits)
                self.numeric_ends[base-1]=digits
                if m.end()<len(line):self.suffixes.add((digits,line[m.end()]))
                pos=m.end()
                if len(digits)>32 or key in self.numbers:continue
                self.numbers[key]=digits
                if re.fullmatch(r"[12]\d{3}",key):
                    self.add_year_splits(key)
                for phrase in set(number_variants(key)):
                    tokens=units(phrase)
                    self.add(tokens,digits)
                    if key.endswith("%"):
                        self.add(("百","分","之")+tokens,digits)
                        self.add(tokens+("percent",),digits)
            base+=len(units(line[pos:]))
        self.terms.difference_update("it we us to at on of or is in as by if am be an no my he do up so".split())
        self.spelled={}
        for term in self.terms:
            key=term.replace("'","")
            self.spelled.setdefault(key,set()).add(term)
            for j in range(1,len(key)+1):self.prefixes.add(key[:j])

        self.next_letters={}
        for prefix in self.prefixes:self.next_letters.setdefault(prefix[:-1],set()).add(prefix[-1])
        self.starts={s[0] for letter in self.next_letters.get("",()) for s in spellings(letter)}
        if any(key[0]==key[1] for key in self.spelled):
            self.starts.add("double")

    def add(self,src,dst):
        node=self.trie
        for token in src:node=node.setdefault(token,{})
        if node.get(None,dst)==dst:node[None]=dst
        else:node[None]=()

    def add_date(self,month,day,target):
        # Scope ordinals to the manuscript's month, never substitute a bare
        # "first" or "second" elsewhere in a speech containing numbers.
        suffix="th" if 11<=day<=13 else {1:"st",2:"nd",3:"rd"}.get(day%10,"th")
        for name,full in MONTH_NAMES.items():
            if full!=month:continue
            for form in (ordinal(day),str(day)+suffix,str(day),en_integer(day)):
                spoken=units(form)
                self.add((name,)+spoken,target)
                self.add((name,"the")+spoken,target)
                self.add(("the",)+spoken+("of",name),target)

    def add_year_splits(self,key):
        # Preserve whitespace here: "2020 6" can mean 2026, but the
        # continuous five-digit number "20206" must stay intact.
        century,tail=key[:2],key[2:]
        if tail=="00":return
        self.year_splits[century+"00 "+tail]=key
        if int(tail)>=21 and tail[1]!="0":
            split=tail[0]+"0 "+tail[1]
            for prefix in (century,en_integer(int(century)),en_integer(int(century)*100)):
                self.year_splits[prefix+" "+split]=key
            self.year_splits[century+split]=key

    def letters(self,raw,start):
        # Consume grouped letters (TS PA), isolated names and their common
        # Chinese transcriptions. An incomplete path is never a match.
        pending=[(start,"")]
        seen=set()
        found=set()
        while pending:
            i,prefix=pending.pop()
            if (i,prefix) in seen:continue
            seen.add((i,prefix))
            for term in self.spelled.get(prefix,()):
                found.add((i,term))
            if i==len(raw):continue
            token=raw[i]
            if token.endswith("'s"):token=token[:-2]+"s"
            if token.isascii() and prefix+token in self.prefixes:
                pending.append((i+1,prefix+token))
            for letter in self.next_letters.get(prefix,()):
                if token=="double" and prefix+letter*2 in self.prefixes:
                    for form in ((letter,),*spellings(letter)):
                        if raw[i+1:i+1+len(form)]==form:
                            pending.append((i+1+len(form),prefix+letter*2))
                for form in spellings(letter):
                    if raw[i:i+len(form)]==form:
                        pending.append((i+len(form),prefix+letter))
        if not found:return None
        end=max(x[0] for x in found)
        options=[term for i,term in found if i==end]
        if len(options)==1:return end,(options[0],)

    def normalize_text(self,text):
        if self.year_splits:
            text=re.sub(r"(?<!\w)(?:[12]\d00\s+\d{2}|[12]\d[2-9]0\s+[1-9]|"
                        r"(?:[12]\d|[a-z]+(?:\s+(?:thousand|hundred))?)\s+[2-9]0\s+[1-9])(?!\d)",
                        lambda m:self.year_splits.get(" ".join(m[0].lower().split()),m[0]),
                        text,flags=re.I)
        # R2T2 may emit separate tens and units in e.g. "100 and 20 5".
        # Require an actual word boundary, never reinterpret "100 and 205".
        if self.numbers and "and" in text.lower():
            def separated(m):
                combined=str(int(m[1])+int(m[2])+int(m[3]))
                return combined if combined in self.numbers else m[0]
            text=re.sub(r"(?<!\d)([1-9]\d*00)\s+and\s+([2-9]0)\s+([1-9])(?!\d)",
                        separated,text,flags=re.I)
        return self.normalize(units(text))

    def normalize(self,raw):
        out=[]
        i=0
        while i<len(raw):
            best=self.letters(raw,i) if raw[i] in self.starts or raw[i] in self.prefixes else None
            node=self.trie
            j=i
            while j<len(raw) and raw[j] in node:
                node=node[raw[j]]
                j+=1
                if not node.get(None):continue
                # Do not replace a spoken sub-number in a longer, unmatched amount.
                if (j<len(raw) and raw[j] in ("十","百","千","万","亿","hundred","thousand","million")
                        and (node[None],raw[j]) not in self.suffixes):continue
                if j<len(raw) and raw[j] in ZH and raw[j-1] in "十百千万亿":continue
                if not best or j>best[0]:best=j,node[None]
            if best:
                i,items=best
                out.extend(items)
            else:
                out.append(raw[i])
                i+=1
        return tuple(out)
