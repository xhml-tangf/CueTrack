# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Same audio and tracker on the previous Small baseline (Windows)."""
from experiments.recognize import Whisper
from benchmarks.stream_suite import run

class Baseline:
    def __init__(self):
        self.model=Whisper("small").model
    def __call__(self,t,lang):
        tick=.5
        while tick*16000<=len(t.samples):
            b=int(tick*16000)
            audio=t.read(max(0,b-56000),b)
            seg,_=self.model.transcribe(audio,language="en" if lang=="en" else "zh",
                         beam_size=1,temperature=0,condition_on_previous_text=False,
                         without_timestamps=True,max_new_tokens=80,vad_filter=False)
            t.emit("".join(s.text for s in seg))
            tick+=.25
            while tick<t.elapsed:tick+=.25
        # Overlapping rolling windows do not provide a final full transcript.
        return None

if __name__=="__main__":
    run(Baseline(),"small",["zh","en","mix"])
