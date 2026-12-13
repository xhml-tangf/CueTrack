# SPDX-License-Identifier: AGPL-3.0-only
"""Run unittest from a checkout without installing the desktop package."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
