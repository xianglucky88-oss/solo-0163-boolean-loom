#!/usr/bin/env python3
"""Root alias for :mod:`booleanloom.rational_batch_trainer`."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booleanloom.rational_batch_trainer import *  # noqa: F401,F403
from booleanloom.batch_cli import main

if __name__ == "__main__":
    raise SystemExit(main())
