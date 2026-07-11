#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from archproof.evaluation import evaluate_dataset


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default="tests/fixtures/golden/dataset.json")
    parser.add_argument("--output")
    args = parser.parse_args()

    root = Path.cwd().resolve()
    result = evaluate_dataset(root, root / args.dataset)
    rendered = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return 0 if result["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
