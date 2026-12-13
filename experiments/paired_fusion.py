# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Live R2T2 + Small. No truth labels or sentence timestamps are used here."""
from dataclasses import replace
from cuetrack.alignment.tracker import Tracker,units

class Fusion:
    def __init__(self, script):
        self.primary=Tracker(script)
        self.secondary=Tracker(script)
        self.position=None
        self.hint=None
        self.promoted=None
        self.last_words=()
        self.last_change=0.
        self.newest=0.
        self.actions=[]

    def update(self,src,text,now,audio):
        # Workers finish out of order. A late transcript cannot revise recent progress.
        if src=="r2":
            words=units(text)[-16:]
            changed=words!=self.last_words
            if changed:
                self.last_change=audio
                self.last_words=words
            if self.position is None or (audio>=self.newest and
                     (changed or audio-self.last_change<1.25)):
                self.position=self.primary.feed(text,now)
                self.newest=audio
                if self.position.advanced:self.promoted=None
            else:
                self.position=replace(self.position,advanced=False)
        elif src=="small":
            alt=self.secondary.feed(text,now)
            if alt.advanced:self.hint=(alt,now,audio)
            if self.position is None:self.position=self.primary.feed("",now)
            self.position=replace(self.position,advanced=False)
            # Same aligner and jump gates as the baseline. Only a new Small
            # position with enough support can take over during a stall.
            if (audio>self.newest and audio-self.last_change>=1.25 and now-audio<=.75
                    and alt.advanced and alt.offset>=2):
                self.position=self.primary.feed(text,now)
                self.newest=audio
                if self.position.advanced:
                    self.promoted=None
                    self.actions.append(dict(at=now,kind="rescue",line=self.position.line))
        else:
            raise ValueError(src)
        p=self.position
        if self.hint and p.peek_line is not None and self.promoted is None:
            alt,received,acoustic=self.hint
            length=len(self.primary.lines[p.line])
            if (now-received<=.5 and now-acoustic<=.75 and alt.line==p.line
                    and alt.offset==length and p.offset==length-1):
                self.promoted=p.peek_line
                self.actions.append(dict(at=now,kind="promote",line=p.peek_line))
        if self.promoted is not None:
            return replace(p,prompt_line=self.promoted,peek_line=None)
        return p
