# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Analyze live positions, pairing Small decodes by exact audio endpoint."""
import argparse
import csv
import json
import statistics

from benchmarks.evaluate import score_trace, percentile, measure
from benchmarks.scenarios import ROOT

OUT = ROOT / "results" / "paired"
MODES = ("small", "dual")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def summarize(values):
    return dict(n=len(values), p50=percentile(values,50), p95=percentile(values,95),
                mean=round(statistics.mean(values),1) if values else None)


def monitor(path):
    with path.open(encoding="utf8") as file:
        return [(int(m), int(u)) for _,m,u,p in csv.reader(file)]


def overlap(call, tasks):
    return any(task["begin"] < call["finish"] and call["begin"] < task["finish"]
               for task in tasks)


def analyze(data, name):
    assert data["realtime"] and all(d == ["cuda","float16"] for d in data["devices"])
    assert len(data["devices"]) == (1 if data["model"]=="small" else 2)
    rows = data["rows"]
    assert all(r["audio"] <= r["begin"] <= r["finish"] <= r["available"] for r in rows)
    assert all(a["available"] <= b["available"] for a,b in zip(rows,rows[1:]))
    small = [r for r in rows if r["source"]=="small"]
    turbo = [r for r in rows if r["source"]=="turbo"]
    primary = {r["audio"]: r for r in small}
    assert len(primary) == len(small)
    assert all(0 < r["audio"] <= data["duration"] and r["at"] >= r["available"] for r in small)
    assert all(t["begin"] >= primary[t["audio"]]["at"] for t in turbo)
    assert all(b["audio"]-a["audio"] >= data["cooldown"] for a,b in zip(turbo,turbo[1:]))
    assert all("ignored" in t or t["available"]-t["audio"] <= data["max_age"] for t in turbo)
    latest = -1
    for r in rows:
        if r.get("position",{}).get("advanced"):
            assert r["audio"] > latest, "Stale ASR output moved the cursor"
            latest = r["audio"]
    for series in (small,turbo):
        assert all(a["finish"] <= b["begin"] for a,b in zip(series, series[1:]))
    trace = [dict(**r["position"], at=r["at"], audio=r["audio"], source=r["source"],
                  align_ms=r["align_ms"]) for r in rows if "position" in r]
    score = score_trace(dict(data, rows=small), name, data["script"], trace)
    metrics = score["summary"]
    metrics.update(requests=len(turbo),
                   ignored=sum("ignored" in r for r in turbo),
                   assisted=sum(r.get("position",{}).get("advanced", False) for r in turbo),
                   turbo_first=sum(c["first_source"]=="turbo" for c in score["checks"]),
                   ticks=len(small), expected=int(data["duration"]/data["tick"])-1,
                   late_ticks=sum(r["at"]-r["audio"] >= data["tick"] for r in small),
                   under_load=sum(overlap(r,turbo) for r in small))
    if data["model"] == "dual":
        # Keep the Small hypotheses and receipt times from this exact run.
        # Removing Turbo responses isolates corrections from inference slowdown.
        shadow = measure(dict(data, rows=small), name)
        score["without_corrections"] = dict(summary=shadow["summary"], checks=shadow["checks"])
    return score


def report(folder):
    files = {mode:{p.stem:p for p in (folder/mode).glob("*.json")} for mode in MODES}
    groups = {mode:{} for mode in MODES}
    for mode in MODES:
        for case,path in files[mode].items():
            groups[mode][case] = analyze(read(path), case)
            s = groups[mode][case]["summary"]
            print(mode, case, s["located"], s["reached_end"], s["p50_ms"],s["p95_ms"],
                  s["recovery_ms"], "mistakes",s["wrong_line_moves"],s["detour_moves"],
                  "help",s["assisted"],"/",s["requests"],"overlap",s["under_load"])
            if mode == "dual":
                shadow = groups[mode][case]["without_corrections"]["summary"]
                print("  disabled",shadow["located"],shadow["recovery_ms"])
    shared = sorted(files["small"].keys() & files["dual"].keys())
    if not shared:
        return
    samples = {mode:[] for mode in MODES}
    speeds = {mode:{} for mode in MODES}
    busy = set()
    turbo_ms = []
    for case in shared:
        base, dual = [read(files[mode][case]) for mode in MODES]
        for k in ("audio_sha256","script","events","tick","window","duration"):
            assert base[k] == dual[k], (k,case)
        for mode,data in zip(MODES,(base,dual)):
            samples[mode].extend(monitor(files[mode][case].with_suffix(".csv")))
            tasks = [r for r in data["rows"] if r["source"]=="turbo"]
            turbo_ms.extend(t["inference_ms"] for t in tasks)
            for r in data["rows"]:
                if r["source"]=="small":
                    key = (case, r["audio"])
                    speeds[mode][key] = r["inference_ms"]
                    if overlap(r,tasks):
                        busy.add(key)
    paired = speeds["small"].keys() & speeds["dual"].keys()
    metrics = {"cases":shared, "turbo_ms":summarize(turbo_ms)}
    for mode in MODES:
        g = [groups[mode][case]["summary"] for case in shared]
        rec = [t for s in g for t in s["recovery_ms"].values() if t is not None]
        metrics[mode] = dict(small_ms=summarize(list(speeds[mode].values())),
                             peak_mib=max(m for m,u in samples[mode]),
                             gpu_mean=round(statistics.mean(u for m,u in samples[mode]),1),
                             samples=len(samples[mode]), recovery_ms=summarize(rec),
                             speech_ms=summarize([c["first_ms"] for case in shared
                                                 if case in ("continuous","clean")
                                                 for c in groups[mode][case]["checks"]
                                                 if c["first_ms"] is not None]),
                             **{k:sum(s[k] for s in g) for k in
                                ("ticks","expected","late_ticks","requests","ignored","assisted",
                                 "turbo_first","wrong_line_moves","detour_moves")})
    for label, keys in (("overlap",paired & busy), ("no_overlap",paired - busy)):
        metrics[label] = {mode:summarize([speeds[mode][k] for k in keys]) for mode in MODES}
        metrics[label]["delta_ms"] = summarize([speeds["dual"][k]-speeds["small"][k] for k in keys])
    print(json.dumps(metrics,ensure_ascii=False))
    (folder/"analysis.json").write_text(json.dumps(dict(totals=metrics,results=groups),
                                                  ensure_ascii=False, indent=2),encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="trial1")
    report(OUT/parser.parse_args().run)
