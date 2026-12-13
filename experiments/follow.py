# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Run the tracker from a microphone or an audio file. Writes one JSON event per update."""
import argparse
from collections import deque
from dataclasses import asdict
import json
from pathlib import Path
import re
import sys
from threading import Event, Lock

from experiments.recognize import Whisper
from experiments.hybrid import stream_audio, track, WIDTH
from benchmarks.scenarios import RATE
from cuetrack.alignment.tracker import Position, units
from faster_whisper.audio import decode_audio
import numpy as np


def split_script(text):
    text = re.sub(r"(?<=[。！？!?])|(?<=\.)\s+", "\n", text)
    return [s.strip() for s in text.splitlines() if units(s)]


def microphone(script, model, turbo, device):
    import sounddevice as sd
    packets = deque(maxlen=WIDTH//320)
    lock, arrived = Lock(), Event()
    overrun = Event()

    def receive(data, frames, clock, status):
        if status.input_overflow:
            overrun.set()
        with lock:
            packets.append(data[:, 0].copy())
            arrived.set()

    def snapshot(tick):
        if not arrived.wait(2):
            raise RuntimeError("No microphone data received")
        with lock:
            buf = np.concatenate(packets)
            arrived.clear()
        if overrun.is_set():
            print("Audio input overflow", file=sys.stderr)
            overrun.clear()
        return buf

    with sd.InputStream(device=device, samplerate=RATE, blocksize=320, channels=1,
                        dtype="float32", callback=receive):
        yield from track(script, model, turbo, snapshot)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("script", type=Path, help="UTF-8 Chinese script")
    parser.add_argument("--model", default="small")
    parser.add_argument("--dual", action="store_true", help="Small with asynchronous Turbo corrections")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--mic", action="store_true")
    source.add_argument("--audio", type=Path)
    parser.add_argument("--device", type=int)
    args = parser.parse_args()
    if args.dual and args.model != "small":
        parser.error("--dual requires --model small")
    script = split_script(args.script.read_text(encoding="utf-8-sig"))
    if not script:
        parser.error("No readable sentences")
    model = Whisper(args.model)
    turbo = Whisper("large-v3-turbo") if args.dual else None
    if args.mic:
        stream = microphone(script, model, turbo, args.device)
    else:
        audio = decode_audio(str(args.audio), sampling_rate=RATE)
        stream = stream_audio(script, np.pad(audio, (0, RATE)), model, turbo)
    previous = None
    for packet in stream:
        if "position" not in packet:
            continue
        position = Position(**packet["position"])
        if position.advanced or previous != position.status:
            event = dict(**asdict(position), sentence=script[position.prompt_line],
                         peek_sentence=script[position.peek_line] if position.peek_line is not None else None,
                         seconds=round(packet["at"], 3),
                         model="large-v3-turbo" if packet["source"]=="turbo" else args.model)
            print(json.dumps(event, ensure_ascii=False), flush=True)
        previous = position.status


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
