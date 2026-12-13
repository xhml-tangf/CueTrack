# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Capture GPU hypothesis timing separately so tracking changes can be replayed."""
import argparse
import json
import time

from experiments.recognize import Whisper, replay
from benchmarks.scenarios import scenarios, RATE, ROOT

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("models", nargs="+")
    parser.add_argument("--realtime", action="store_true")
    parser.add_argument("--cases", nargs="+", choices=["clean", "degraded", "mumble", "detour", "holdout", "continuous"])
    parser.add_argument("--tick", type=float, default=0.25)
    parser.add_argument("--window", type=float, default=3.5)
    parser.add_argument("--run", choices=["paced", "fast", "blocks", "lowlatency"])
    args = parser.parse_args()
    if not 0.05 <= args.tick <= args.window or args.window > 25:
        parser.error("Choose a tick >= 50 ms and a window of 1 tick to 25 seconds")
    for name in args.models:
        start = time.perf_counter()
        model = Whisper(name)
        print(name, model.model.model.device, model.model.model.compute_type, "startup", time.perf_counter()-start, flush=True)
        output = ROOT / "results" / (args.run or ("paced" if args.realtime else "fast")) / name
        output.mkdir(parents=True, exist_ok=True)
        for case, script, events, audio in scenarios():
            if args.cases and case not in args.cases:
                continue
            started = time.perf_counter()
            rows = list(replay(model, audio, args.tick, args.window, args.realtime))
            entry = dict(model=name, device=model.model.model.device, compute=model.model.model.compute_type,
                         realtime=args.realtime, tick=args.tick, window=args.window, script=script,
                         events=events, duration=len(audio)/RATE, rows=rows)
            temp = output / (case+".tmp")
            temp.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf8")
            temp.replace(output / (case+".json"))
            print(case, len(rows), "windows", round(time.perf_counter()-started,2), "s", flush=True)
        del model
