# SPDX-FileCopyrightText: 2026 Edward
# SPDX-License-Identifier: AGPL-3.0-only
"""New SEAME clips, never included in the earlier paired comparison."""
from benchmarks import stream_data as sd
NEW=[7,26,36,50,38,78,41,44,46,8,17,45]

if __name__=="__main__":
    sd.SOURCES={"fresh":(*sd.SOURCES["mix"][:3],NEW)}
    sd.download()
