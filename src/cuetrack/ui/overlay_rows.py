# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Wrap for display only. ASR always sees the original sentences."""
from dataclasses import dataclass
import re
from functools import lru_cache
import unicodedata
from cuetrack.alignment.tracker import units, WORDS, DIGITS, FILLERS


@lru_cache(maxsize=256)
def word_spans(text):
    """Map 1-based tracker offsets to half-open UTF-16 ranges in the original Qt text."""
    normalized=unicodedata.normalize("NFKC",text).lower().translate(DIGITS)
    # Map each expansion (e.g. a ligature or full-width number) back to
    # its source. Qt counts a supplementary character as two code units.
    source=[]
    pos=0
    for m in re.finditer(r".[\u0300-\u036f]*",text,re.DOTALL):
        chars=m[0]
        end=pos+len(chars.encode("utf-16-le"))//2
        source.extend([(pos,end)]*len(unicodedata.normalize("NFKC",chars).lower()))
        pos=end
    if len(source)!=len(normalized):
        # Rare multi-codepoint compositions. Avoid marking the wrong word.
        return ()
    return tuple((source[m.start()][0],source[m.end()-1][1])
                 for m in WORDS.finditer(normalized) if m[0] not in FILLERS)


def split_script(text):
    raw=re.sub(r"""([。！？!?]+[”’"」』】）)]*|\.[”’"’)]*(?=\s|$))""",r"\1\n",text)
    return [s.strip() for s in raw.splitlines() if units(s)]


@dataclass(frozen=True)
class Row:
    line:int
    start:int
    end:int
    text:str
