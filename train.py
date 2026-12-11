#!/usr/bin/env python3
"""Conventional root alias for ``python train.py train-batch ...``."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booleanloom.batch_cli import main

if __name__ == "__main__":
    raise SystemExit(main())
