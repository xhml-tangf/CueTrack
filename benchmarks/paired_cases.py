# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
import numpy as np
from benchmarks.stream_suite import suite, RATE
from benchmarks.paired_data import IDS

CASES = ("mix","zh","en","switch")
ROOT = Path("results/paired")

def scenario(case):
    if case=="fresh":
        from benchmarks.return_data import NEW
        return suite("fresh",extra_ids=NEW)
    script,events,samples=suite(case,extra_ids=IDS if case=="switch" else None)
    if case!="mix":
        kernel=np.hanning(9)
        samples=np.convolve(samples,kernel/kernel.sum(),mode="same").astype(np.float32)
        for event in events:
            for fraction in (.24,.65):
                start=round(RATE*(event["onset"]+(event["stop"]-event["onset"])*fraction))
                samples[start:start+round(.12*RATE)] *= .035
    return script,events,samples
