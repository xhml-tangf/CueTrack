# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Realtime Small with an optional, bounded, asynchronous Turbo second opinion."""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from dataclasses import asdict
from time import perf_counter, sleep

import numpy as np

from cuetrack.alignment.tracker import Tracker
from benchmarks.scenarios import RATE

TICK = .25
WIDTH = round(3.5*RATE)
STALL = 1.25
COOLDOWN = .75
MAX_AGE = .75


def needs_help(tracker, audio_time, last_request, samples):
    return (audio_time - (tracker.last_move or 0) >= STALL
            and audio_time - last_request >= COOLDOWN
            and np.mean(samples[-RATE//3:]**2) > 1e-5)


def decode(model, buf, start):
    begin = perf_counter()
    text = model.read(buf)
    return begin-start, perf_counter()-start, text


def track(script, small, turbo, snapshot, duration=float("inf")):
    """One authority for positions. Workers only transcribe immutable audio."""
    tracker = Tracker(script)
    last_request = -COOLDOWN
    last_advance = -1
    pending_audio = -1
    active = {}
    tick = .5
    with ThreadPoolExecutor(max_workers=2) as pool:
        start = perf_counter()
        while tick <= duration or active:
            now = perf_counter()-start
            done = [key for key,job in active.items() if job[0].done()]
            if done:
                key = min(done, key=lambda k: active[k][0].result()[1])
                future, audio, buf = active.pop(key)
                begin, finish, text = future.result()
                now = perf_counter()-start
                row = dict(source=key, audio=audio, begin=begin, finish=finish,
                           inference_ms=(finish-begin)*1000, text=text, available=now)
                if key == "turbo" and (audio <= last_advance or now-audio > MAX_AGE):
                    row["ignored"] = "superseded" if audio <= last_advance else "expired"
                else:
                    # Two transcriptions of one chunk cannot confirm a distant jump.
                    previous = tracker.pending
                    protect = key == "turbo" and pending_audio >= audio
                    if protect:
                        tracker.pending = None
                    pos = tracker.feed(text, now)
                    if protect and not pos.advanced:
                        tracker.pending = previous
                    at = perf_counter()-start
                    if tracker.pending is not previous:
                        pending_audio = audio if tracker.pending else -1
                    if pos.advanced:
                        last_advance = audio
                    row.update(position=asdict(pos), at=at, align_ms=(at-now)*1000)
                    if (key == "small" and turbo is not None and "turbo" not in active
                            and needs_help(tracker, audio, last_request, buf)):
                        active["turbo"] = (pool.submit(decode, turbo, buf, start), audio, buf)
                        last_request = audio
                yield row
            elif tick <= duration and now >= tick:
                # Do not queue stale audio behind a slow GPU call.
                if "small" not in active and now-tick < TICK:
                    buf = snapshot(tick)
                    active["small"] = (pool.submit(decode, small, buf, start), tick, buf)
                tick += TICK
            elif active:
                wait([v[0] for v in active.values()], timeout=max(0,tick-now) if tick <= duration else None,
                     return_when=FIRST_COMPLETED)
            else:
                sleep(max(0, tick-now))


def stream_audio(script, samples, small, turbo=None):
    def snapshot(tick):
        end = round(tick*RATE)
        return samples[max(0, end-WIDTH):end]
    yield from track(script, small, turbo, snapshot, len(samples)/RATE)
