# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""Separate SEAME test clips. Keep the previous corpus unchanged."""
from benchmarks import stream_data as sd

IDS = [18, 19, 25, 29, 62, 79, 32, 28, 2, 13, 35, 47]

if __name__=="__main__":
    sd.SOURCES={"switch": (*sd.SOURCES["mix"][:3],IDS)}
    sd.download()
