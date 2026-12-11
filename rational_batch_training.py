#!/usr/bin/env python3
"""Root compatibility wrapper for the rational batch trainer."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booleanloom.batch_cli import main
from booleanloom.batch_core import compute_job, run_rational_batch
from booleanloom.batch_publication import PublicationLedger, submit_job

__all__ = ["main", "compute_job", "run_rational_batch", "PublicationLedger", "submit_job"]

if __name__ == "__main__":
    raise SystemExit(main())
