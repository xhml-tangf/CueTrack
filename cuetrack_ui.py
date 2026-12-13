# SPDX-License-Identifier: AGPL-3.0-only
"""Source entry point retained for existing Windows desktop shortcuts."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from cuetrack.app.cuetrack_ui import main


if __name__ == "__main__":
    sys.exit(main())
