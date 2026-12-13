# SPDX-License-Identifier: AGPL-3.0-only
"""Local speech tracking for the CueTrack desktop prompter."""
from pathlib import Path

# The source launcher keeps documents, models and fixtures in the checkout.
# The portable launcher supplies its own per-user data and engine paths.
ROOT = Path(__file__).resolve().parents[2]
