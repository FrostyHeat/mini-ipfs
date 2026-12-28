"""Make service packages importable without installing them."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Services ship as separate images, so tests import them straight from the repo.
sys.path.insert(0, str(ROOT / "node"))
sys.path.insert(0, str(ROOT / "uploader"))
