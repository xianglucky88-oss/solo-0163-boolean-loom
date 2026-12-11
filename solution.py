#!/usr/bin/env python3
"""Universal solution entry point for the rational batch training task.

Supported invocations:

* ``python solution.py train-batch --job job.json [--ledger ledger.json]``
* ``python solution.py job.json``
* ``python solution.py job.json result.json``
* ``cat job.json | python solution.py`` (pure computation, no ledger)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from booleanloom.batch_cli import main as batch_main
from booleanloom.batch_publication import submit_job
from booleanloom.rational_io import jsonable


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    if not args:
        job = json.load(sys.stdin)
        envelope = submit_job(job)
        json.dump(jsonable(envelope), sys.stdout, ensure_ascii=False, sort_keys=True, indent=2)
        sys.stdout.write("\n")
        return 0

    if len(args) == 1 and Path(args[0]).is_file():
        return batch_main(["train-batch", "--job", args[0]])
    if len(args) == 2 and Path(args[0]).is_file():
        return batch_main(["train-batch", "--job", args[0], "--output", args[1]])
    return batch_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
