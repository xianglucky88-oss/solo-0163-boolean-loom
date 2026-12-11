"""Command-line entry point for recomputable rational batch training."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .batch_publication import PublicationLedger, load_job_path, submit_job
from .evidence_delivery import build_evidence_packet
from .rational_io import jsonable, read_json_file


def _print_json(value: object, output: str | Path | None) -> None:
    text = json.dumps(jsonable(value), ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if output is not None:
        Path(output).write_text(text, encoding="utf-8")
    sys.stdout.write(text)


def _train_command(args: argparse.Namespace) -> int:
    job = load_job_path(args.job)
    ledger = PublicationLedger(args.ledger) if args.ledger else None
    envelope = submit_job(job, ledger)
    _print_json(envelope, args.output)
    return 0


def _evidence_pack_command(args: argparse.Namespace) -> int:
    spec = read_json_file(args.spec)
    packet = build_evidence_packet(spec)
    _print_json(packet, args.output)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m booleanloom",
        description="Frozen-rule, old-prior, exact rational batch training replay.",
    )
    subparsers = parser.add_subparsers(dest="command")

    train = subparsers.add_parser(
        "train-batch",
        aliases=["train", "replay", "rational-batch", "rational-train", "batch-train", "run-training"],
        help="Load a complete job/package and run one deterministic training step.",
    )
    train.add_argument("--job", required=True, help="Job JSON file or package directory")
    train.add_argument("--ledger", help="JSON publication ledger path")
    train.add_argument("--output", help="Write the JSON envelope to this file")
    train.set_defaults(handler=_train_command)

    pack = subparsers.add_parser(
        "evidence-pack",
        aliases=["evidence-delivery"],
        help="Build numeric evidence records without exporting raw evidence.",
    )
    pack.add_argument("--spec", required=True, help="Evidence-station build specification")
    pack.add_argument("--output", help="Write the numeric packet to this file")
    pack.set_defaults(handler=_evidence_pack_command)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help(sys.stderr)
        return 2
    try:
        return int(handler(args))
    except Exception as exc:  # CLI boundary: report exact contract failure as JSON.
        error = {"status": "error", "error_type": type(exc).__name__, "error": str(exc)}
        _print_json(error, getattr(args, "output", None))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
