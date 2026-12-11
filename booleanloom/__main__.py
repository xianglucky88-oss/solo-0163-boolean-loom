"""Command line entry point for exact inference and rational batch training."""

import argparse
import json
import sys

from .demo import CASES

BATCH_COMMANDS = {
    "train-batch",
    "train",
    "replay",
    "rational-batch",
    "rational-train",
    "batch-train",
    "run-training",
    "evidence-pack",
    "evidence-delivery",
}


def run_demo(workflow: str) -> None:
    print(json.dumps(CASES[workflow](), ensure_ascii=False, sort_keys=True))


def print_help() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m booleanloom",
        description="布尔逻辑精确推断示例与可重算有理批训练。",
    )
    parser.add_argument(
        "workflow",
        nargs="?",
        choices=sorted(CASES),
        help="运行内置 Boolean Loom 工作流示例",
    )
    parser.print_help()
    print("\nRational batch commands:")
    print("  train-batch (train/replay/rational-batch)  运行有理批训练")
    print("  evidence-pack (evidence-delivery)          生成证据数值包")
    print("\nSee RATIONAL_TRAINING.md for the complete JSON contract.")


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] in ("-h", "--help"):
        print_help()
        return 0
    if arguments and arguments[0] in CASES:
        parser = argparse.ArgumentParser(description="布尔逻辑与精确概率推断示例")
        parser.add_argument("workflow", choices=CASES)
        workflow = parser.parse_args(arguments).workflow
        run_demo(workflow)
        return 0
    if arguments and arguments[0] in BATCH_COMMANDS:
        from .batch_cli import main as batch_main

        return batch_main(arguments)
    if not arguments:
        print_help()
        return 2
    from .batch_cli import main as batch_main

    return batch_main(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
