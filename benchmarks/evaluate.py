# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Evaluate tracker output only after each causal ASR response arrives."""
import argparse
from dataclasses import asdict
import json
from time import perf_counter

import numpy as np
from benchmarks.scenarios import clip, speech_bounds, ROOT
from cuetrack.alignment.tracker import Tracker, units

# Read the same audio against a script with synonyms, filler omissions and reordered clauses.
ALTERNATE = [
    "甚至出现交易几乎停下来的情况", "一二线城市目前也处于调整中", "但由于聚集了过多公共资源",
    "为避开三四线城市明显过剩的市场风险", "标杆房企一定会调整市场战略", "所以土地储备至关重要",
    "苹果打算进军汽车产业", "对此老毕持有保留意见", "如果库克真的有此意",
    "苹果下一个颠覆的目标就是汽车", "马斯克是商界新一代万人迷", "人气不比乔布斯在世时差",
]


def percentile(values, q):
    return round(float(np.percentile(values, q)), 1) if values else None


def measure(data, case, phonetic=True):
    script = ALTERNATE if case == "reword" else data["script"]
    tracker = Tracker(script, phonetic)
    trace = []
    for row in data["rows"]:
        begin = perf_counter()
        pos = tracker.feed(row["text"], row["available"])
        cost = perf_counter()-begin
        trace.append(dict(**asdict(pos), audio=row["audio"], at=row["available"]+cost,
                          align_ms=cost*1000))
    return score_trace(data, case, script, trace, phonetic)


def score_trace(data, case, script, trace, phonetic=True):
    """Use the same deadlines for live positions and deterministic ASR replays."""
    checks = []
    wrong_moves = []
    previous = -1
    for idx, event in enumerate(data["events"]):
        i = event["line"]
        on, off = speech_bounds(clip(event["source"]))
        start = event["start"]+on-event.get("trim", 0)
        end = event["start"]+off-event.get("trim", 0)
        # No credit for a position left over from before this utterance.
        next_onset = data["duration"]
        if idx+1 < len(data["events"]):
            following = data["events"][idx+1]
            next_onset = (following["start"]-following.get("trim", 0)
                          +speech_bounds(clip(following["source"]))[0])
        deadline = min(end+.5, next_onset)
        # A pending decode of the previous line can still display the next one.
        outputs = [t for t in trace if t["advanced"] and start <= t["at"] <= deadline]
        moves = [t for t in outputs if t["audio"] >= start]
        if i < 0:
            wrong_moves.extend(t for t in moves if t["audio"] >= start+.4)
            previous = -1
            continue
        valid = [t for t in moves if t["line"] == i and t["offset"] >= 2]
        first = valid[0] if valid else None
        late = None
        if not first and event["recovery"]:
            late = next((t for t in trace if t["advanced"] and t["line"] == i and
                         t["offset"] >= 2 and deadline < t["at"] <= next_onset), None)
        near_end = [t for t in valid if t["offset"] >= len(units(script[i]))-1]
        before = [t for t in trace if t["at"] <= start]
        ready = bool(before and before[-1]["prompt_line"] == i)
        prior_end = next((r for r in reversed(trace) if r["at"] <= start and r["advanced"]), None)
        preview = [t for t in outputs if t["prompt_line"] == i]
        show_ms = None
        visible_ms = None
        lead_ms = None
        if previous >= 0 and i == previous+1:
            if ready:
                show_ms = 0
            elif preview:
                show_ms = round((preview[0]["at"]-start)*1000)
            if ready or (before and before[-1]["peek_line"] == i):
                visible_ms = 0
                since = start
                for update in reversed(before):
                    if i not in (update["prompt_line"], update["peek_line"]):
                        break
                    since = update["at"]
                lead_ms = round((start-since)*1000)
            else:
                visible = next((t for t in outputs if i in (t["prompt_line"], t["peek_line"])), None)
                if visible:
                    visible_ms = round((visible["at"]-start)*1000)
        previous = i
        checks.append(dict(line=i, source=event["source"], recovery=event["recovery"],
                           onset=round(start,3), end=round(end,3),
                           first_ms=round((first["at"]-start)*1000) if first else None,
                           first_source=first.get("source") if first else None,
                           late_ms=round((late["at"]-start)*1000) if late else None,
                           prompt_wait_ms=show_ms, visible_wait_ms=visible_ms, visible_lead_ms=lead_ms,
                           preview_lead_ms=round((start-prior_end["at"])*1000) if ready and prior_end else None,
                           end_reached=bool(near_end),
                           latest_offset=max((t["offset"] for t in valid),default=0),
                           wrong_lines=[t["line"] for t in moves if t["line"] != i and t["audio"]>start+.45]))
    latencies = [c["first_ms"] for c in checks if c["first_ms"] is not None]
    waits = [c["prompt_wait_ms"] for c in checks if c["prompt_wait_ms"] is not None]
    visible_waits = [c["visible_wait_ms"] for c in checks if c["visible_wait_ms"] is not None]
    summary = dict(model=data["model"], case=case, phonetic=phonetic,
                   lines=len(checks), located=len(latencies),
                   reached_end=sum(c["end_reached"] for c in checks),
                   p50_ms=percentile(latencies,50), p95_ms=percentile(latencies,95),
                   located_1500=sum(t<=1500 for t in latencies),
                   ready_at_onset=sum(t == 0 for t in waits),
                   ready_within_300=sum(t <= 300 for t in waits),
                   prompt_p50_ms=percentile(waits, 50), prompt_p95_ms=percentile(waits, 95),
                   prompt_seen=len(waits),
                   visible_at_onset=sum(t == 0 for t in visible_waits),
                   visible_within_300=sum(t <= 300 for t in visible_waits),
                   lead_p50_ms=percentile([c["visible_lead_ms"] for c in checks if c["visible_lead_ms"] is not None], 50),
                   visible_p95_ms=percentile(visible_waits, 95),
                   transitions=sum(c["recovery"] is None for c in checks)-1,
                   wrong_line_moves=sum(len(c["wrong_lines"]) for c in checks),
                   detour_moves=len(wrong_moves),
                   recovery_ms={c["recovery"]:c["first_ms"] for c in checks if c["recovery"]},
                   late_recovery_ms={c["recovery"]:c["late_ms"] for c in checks if c["late_ms"] is not None},
                   gpu_p50_ms=percentile([r["inference_ms"] for r in data["rows"]],50),
                   gpu_p95_ms=percentile([r["inference_ms"] for r in data["rows"]],95),
                   align_p95_ms=percentile([r["align_ms"] for r in trace],95))
    return dict(summary=summary, checks=checks, false_moves=wrong_moves, positions=trace)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="paced")
    args = parser.parse_args()
    results = ROOT / "results"
    table = []
    for path in sorted((results/args.run).glob("*/*.json")):
        data = json.loads(path.read_text(encoding="utf8"))
        for case in (["clean","reword"] if path.stem=="clean" else [path.stem]):
            for use_sound in (True, False):
                result = measure(data, case, use_sound)
                summary = result["summary"]
                table.append(summary)
                output = results / ("analysis-"+args.run) / path.parent.name
                output.mkdir(parents=True, exist_ok=True)
                filename = case+("-sound" if use_sound else "-text")+".json"
                (output/filename).write_text(json.dumps(result, indent=2), encoding="utf8")
                if use_sound:
                    print(summary["model"],case,summary["located"],summary["reached_end"],
                          summary["p50_ms"],summary["p95_ms"],summary["wrong_line_moves"],
                          summary["detour_moves"],summary["recovery_ms"],flush=True)
    if not table:
        raise ValueError("No replay runs found")
    (results/(args.run+"-summary.json")).write_text(json.dumps(table, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
