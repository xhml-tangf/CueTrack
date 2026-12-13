# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Collect paired trials in separate processes so the control only loads Small."""
import argparse
import hashlib
import json
import subprocess
from time import perf_counter

from experiments.recognize import Whisper
from experiments.hybrid import stream_audio, TICK, WIDTH, COOLDOWN, STALL, MAX_AGE
from benchmarks.scenarios import ROOT, RATE, scenarios

CASES = ["detour", "holdout", "continuous", "degraded", "clean"]
OUT = ROOT / "results" / "paired"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["small", "dual"])
    parser.add_argument("--cases", choices=CASES+["mumble"], nargs="+", default=CASES)
    parser.add_argument("--run", type=str, default="trial1")
    args = parser.parse_args()
    output = OUT / args.run / args.mode
    output.mkdir(parents=True, exist_ok=True)
    cases = {name: (script, events, audio) for name,script,events,audio in scenarios()}
    models = [Whisper("small")]
    if args.mode == "dual":
        models.append(Whisper("large-v3-turbo"))
    devices = [(m.model.model.device,m.model.model.compute_type) for m in models]
    print(args.mode, devices, flush=True)
    for name in args.cases:
        script, events, audio = cases[name]
        with (output/(name+".csv")).open("w") as log:
            monitor = subprocess.Popen(["nvidia-smi","-i","0",
                "--query-gpu=timestamp,memory.used,utilization.gpu,power.draw",
                "--format=csv,noheader,nounits","-lms","250"],stdout=log,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                start = perf_counter()
                rows = list(stream_audio(script,audio,*models))
                elapsed = perf_counter()-start
            finally:
                monitor.terminate()
                monitor.wait()
        data = dict(model=args.mode, devices=devices, duration=len(audio)/RATE,
                    realtime=True, elapsed=elapsed, audio_sha256=hashlib.sha256(audio).hexdigest(),
                    tick=TICK, window=WIDTH/RATE, stall=STALL, cooldown=COOLDOWN, max_age=MAX_AGE,
                    script=script, events=events, rows=rows)
        temp = output / (name+".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
        temp.replace(output / (name+".json"))
        print(name, len(rows), "turbo",sum(r["source"]=="turbo" for r in rows), round(elapsed,2), flush=True)


if __name__ == "__main__":
    main()
