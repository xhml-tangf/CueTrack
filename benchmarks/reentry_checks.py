# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Causal counterfactuals. Audio and ASR text unchanged. Only script foils vary."""
import json
from dataclasses import asdict
from pathlib import Path
from cuetrack.alignment.tracker import units
from benchmarks.stream_suite import score
from cuetrack.alignment.script_tracker import ScriptTracker
from cuetrack.alignment.recovery import RecoveryTracker

ROOT=Path("results/paired")
CASES=("switch","mix","zh","en","fresh")
MODES={"c":("before_speed",ScriptTracker),"c_v2":("after_speed",RecoveryTracker),
       "c_hint":("terms_probe",RecoveryTracker)}

def data(mode,k):
    folder,_=MODES[mode]
    return json.loads((ROOT/folder/f"{mode}-{k}.json").read_text(encoding="utf8"))

def foils(d,kind):
    script=list(d["script"])
    for i,e in enumerate(d["events"]):
        off=e["index"]==-1
        resume=i and not off and d["events"][i-1]["index"]==-1
        if kind.startswith("aside") and off:
            width=int(kind[5:] or "2")
            ending=" 预算表放在办公室" if width==2 else " 应该避免的问题"
            script.append(" ".join(units(e["ref"])[:width])+ending)
        if kind=="prefix" and resume:
            script.append(" ".join(units(e["ref"])[:4])+" 预算表放在办公室")
        if kind=="repeat" and resume:
            script.append(e["ref"])
    return script

def replay(d,cls,kind="plain"):
    script=foils(d,kind)
    tracker=cls(script)
    rows=[]
    for r in d["rows"]:
        pos=tracker.feed(r["tail"],r["received"])
        rows.append(dict(r,**asdict(pos)))
    simulated=dict(d,rows=rows,script=script)
    s=score(simulated)
    s["foils"]=sum(r["advanced"] and r["line"]>=len(d["script"]) for r in rows)
    s["bad"]=errors(simulated)
    return s

def errors(d):
    # Start at the very first audio sample of each event. A final update
    # for the immediately preceding line is recorded separately as carry.
    bad=[]
    for i,e in enumerate(d["events"]):
        stop=d["events"][i+1]["onset"] if i+1<len(d["events"]) else d["duration"]+.5
        for r in d["rows"]:
            if not r["advanced"] or not (e["onset"]<=r["audio"]<stop) or r["line"]==e["index"]:continue
            carry=(i>0 and r["line"]==d["events"][i-1]["index"] and r["audio"]<e["onset"]+.45)
            bad.append((i,r["line"],round(r["at"],3),"carry" if carry else "wrong"))
    return bad

if __name__=="__main__":
    for k in CASES:
        if not (ROOT/"before_speed"/f"c-{k}.json").exists():continue
        d=data("c",k)
        for kind in (["plain"] if k=="mix" else ["plain","prefix","aside","repeat"]):
            for cls in (ScriptTracker,RecoveryTracker):
                s=replay(d,cls,kind)
                print(k,kind,cls.__name__,s["located"],s["recovery"],s["foils"],s["bad"])
