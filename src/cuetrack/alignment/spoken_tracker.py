# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Local script-specific spelling and number handling for Scheme C."""
from cuetrack.alignment.recovery import RecoveryTracker
from cuetrack.alignment.spoken_forms import Forms, ZH


class SpokenTracker(RecoveryTracker):
    def __init__(self,script):
        super().__init__(script)
        self.forms=Forms(script)
        self.has_forms=bool(self.forms.terms or self.forms.numbers)

    def feed(self,text,now):
        if self.has_forms:
            text=" ".join(self.forms.normalize_text(text))
        return super().feed(text,now)

    def _locate(self,heard,lost):
        if not self.has_forms:return super()._locate(heard,lost)
        # A standalone initialism is only one script token. Allow it when
        # it is exactly next in the manuscript, never as a remote jump.
        nxt=self.cursor+1
        if self._fresh and heard and heard==self._current and nxt<len(self.tokens):
            token=self.tokens[nxt]
            if token==heard[-1] and (token in self.forms.terms or
                    (self.forms.numeric_ends.get(nxt)==(token,) and not self._extra_digit(heard,nxt,1)
                     and self._date_matches(heard,nxt))):
                self._reason="next_spoken_term"
                return nxt,False,1
        result=super()._locate(heard,lost)
        if not result:return None
        end,remote,hits=result
        # A similar acronym or a matching last digit is insufficient to
        # mark an entire term as read. Later surrounding speech can re-anchor.
        token=self.tokens[end]
        if token in self.forms.terms and heard[-1]!=token:return None
        digits=self.forms.numeric_ends.get(end)
        if not self._date_matches(heard,end):return None
        if digits and self._extra_digit(heard,end,len(digits)):return None
        if digits and heard[-len(digits):]!=digits:
            if len(digits)<=len(heard) or self.cursor!=end-1 or heard[-1]!=token:return None
        return result

    def _date_matches(self,heard,end):
        date=self.forms.date_ends.get(end)
        return not date or heard[-len(date):]==date

    def _extra_digit(self,heard,end,length):
        # Do not count the end of 4123 as the standalone number 123.
        if len(heard)<=length or heard[-length-1] not in ZH:return False
        return end<length or self.tokens[end-length]!=heard[-length-1]
