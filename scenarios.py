# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Matched and perturbed versions share exactly the same speech boundaries."""
import json
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
AUDIO = ROOT / "fixtures" / "aishell"
RATE = 16000


def clip(index):
    with wave.open(str(AUDIO / f"{index}.audio"), "rb") as wav:
        assert wav.getparams()[:3] == (1, 2, RATE)
        x = np.frombuffer(wav.readframes(wav.getnframes()), "<i2").astype(np.float32) / 32768
    x = x[:len(x) // 160 * 160]
    energy = np.sqrt(np.mean(x.reshape(-1, 160)**2, axis=1))
    active = np.flatnonzero(energy > energy.max() * 0.035)
    x = x[active[0]*160:(active[-1]+1)*160]
    return x * (0.85 / np.abs(x).max())


def degrade(audio, seed):
    # A reproducible acoustic stress test, not an imitation of a specific accent.
    rng = np.random.default_rng(seed)
    kernel = np.hanning(17)
    y = np.convolve(audio, kernel / kernel.sum(), mode="same")
    for start in range(4000, len(y), 10240):
        y[start:start+1280] *= 0.08
    sigma = np.sqrt(np.mean(y**2)) * 10**(-12/20)
    return (y + rng.normal(0, sigma, size=len(y))).astype(np.float32)


def speech_bounds(samples):
    # Estimate the first and last sustained speech energy, excluding room hum.
    diff = np.diff(samples, prepend=0).reshape(-1, 160)
    strength = np.sqrt(np.mean(diff**2, axis=1))
    floor = np.quantile(strength, .10)
    active = strength > max(floor*3.5, np.quantile(strength, .90)*.10)
    sustained = np.flatnonzero(np.convolve(active.astype(int), np.ones(5), mode="same") >= 3)
    return sustained[0]/100, (sustained[-1]+1)/100


def scenarios():
    data = json.loads((AUDIO / "manifest.json").read_text(encoding="utf8"))
    refs = {row["id"]: row["text"] for row in data}
    main_order = [*range(6), *range(4500, 4506)]
    test_order = [*range(1000, 1006), *range(6100, 6106)]
    normal = list(range(len(main_order)))
    # Negative numbers refer to unrelated audio, excluded from the script.
    deviations = [0, 1, -2000, -2001, 2, 3, -2002, -2003, 7, 8, 9, -2004, -2005, 5, 6]
    held_out = [0, 1, -3100, -3101, 2, 3, -3102, -3103, 8, 9, -3104, -3105, 4, 5]
    for name, sequence in (("clean", normal), ("degraded", normal), ("detour", deviations),
                           ("mumble", normal), ("holdout", held_out), ("continuous", normal)):
        order = test_order if name == "holdout" else main_order
        script = [refs[i] for i in order]
        signal = [np.zeros(4000, np.float32)]
        events = []
        last_line = -1
        for line in sequence:
            source = order[line] if line >= 0 else -line
            samples = clip(source)
            onset, finish = speech_bounds(samples)
            trim = 0
            gap = 3200
            if name == "continuous":
                # Keep 80 ms on each side of speech, with no additional gap.
                trim = max(0, round((onset-.08)*RATE))
                samples = samples[trim:round((finish+.08)*RATE)]
                gap = 0
            if name == "degraded":
                samples = degrade(samples, source)
            if name == "mumble":
                # Soften consonants and suppress 120 ms of two syllables per line.
                samples = np.convolve(samples, np.hanning(7)/3, mode="same").astype(np.float32)
                for fraction in (.24, .65):
                    k = int((onset + (finish-onset)*fraction)*RATE)
                    samples[k:k+1920] *= .035
            start = sum(map(len, signal)) / RATE
            recovery = None
            if line >= 0:
                if events and events[-1]["line"] < 0:
                    recovery = "back" if line <= last_line else "skip" if line > last_line+1 else "resume"
                last_line = line
            events.append(dict(start=start, end=start+len(samples)/RATE, line=line,
                               source=source, recovery=recovery, trim=trim/RATE, gap=gap/RATE))
            signal.extend((samples, np.zeros(gap, np.float32)))
        signal.append(np.zeros(RATE, np.float32))
        yield name, script, events, np.concatenate(signal)
