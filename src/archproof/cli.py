from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from archproof.application.decisions import DecisionCurationService
from archproof.application.importer import DecisionImportService
from archproof.application.renderers import render_json, render_markdown
from archproof.config import Settings
from archproof.demo import APPROVED_AT, demo_documents, run_demo
from archproof.domain.models import DecisionStatus
from archproof.evaluation import evaluate_dataset
from archproof.persistence.database import create_database_engine, create_session_factory
from archproof.persistence.repositories import (
    SqlAlchemyDecisionRepository,
    SqlAlchemySourceRepository,
)
from archproof.providers.demo import DemoModelProvider


def _project_root(value: str | None) -> Path:
    root = Path(value).resolve() if value else Path.cwd().resolve()
    if not (root / "examples" / "demo").is_dir():
        raise SystemExit(f"demo data not found under {root}")
    return root


def _demo(args: argparse.Namespace) -> int:
    root = _project_root(args.project_root)
    reports = run_demo(root)
    output_dir = Path(args.output_dir).resolve() if args.output_dir else None
    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)

    for label, report in zip(("violation", "insufficient"), reports, strict=True):
        if args.format in {"json", "both"}:
            rendered_json = render_json(report)
            if output_dir:
                (output_dir / f"{label}.json").write_text(rendered_json + "\n", encoding="utf-8")
            else:
                print(rendered_json)
        if args.format in {"markdown", "both"}:
            rendered_markdown = render_markdown(report)
            if output_dir:
                (output_dir / f"{label}.md").write_text(rendered_markdown, encoding="utf-8")
            else:
                print(rendered_markdown)

    print(
        (
            "Demo complete: violation produced "
            f"{len(reports[0].findings)} finding(s); insufficient evidence "
            f"ended as {reports[1].outcome.value}."
        ),
        file=sys.stderr,
    )
    if len(reports[0].findings) != 1 or reports[1].outcome.value != "abstained":
        return 1
    return 0


def _evaluate(args: argparse.Namespace) -> int:
    root = _project_root(args.project_root)
    dataset = Path(args.dataset)
    if not dataset.is_absolute():
        dataset = root / dataset
    result = evaluate_dataset(root, dataset)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["failed"] == 0 else 1


def _seed_demo_database(args: argparse.Namespace) -> int:
    root = _project_root(args.project_root)
    database_url = args.database_url or Settings().database_url
    sessions = create_session_factory(create_database_engine(database_url))
    sources = SqlAlchemySourceRepository(sessions)
    decisions = SqlAlchemyDecisionRepository(sessions)
    existing = tuple(
        item
        for item in decisions.list_for_repository(args.tenant_id, args.repository_id)
        if item.status is DecisionStatus.ACTIVE
        and item.statement == "HTTP handlers must not import persistence modules directly."
    )
    if existing:
        active = existing[0]
    else:
        candidates = DecisionImportService(
            provider=DemoModelProvider(),
            sources=sources,
            decisions=decisions,
        ).import_documents(
            demo_documents(
                root,
                tenant_id=args.tenant_id,
                repository_id=args.repository_id,
            )
        )
        active = DecisionCurationService(decisions).approve(
            candidates[0],
            approved_by=args.approved_by,
            at=APPROVED_AT,
        )
    print(
        json.dumps(
            {
                "decision_id": active.id,
                "status": active.status.value,
                "tenant_id": active.tenant_id,
                "repository_id": active.repository_id,
                "evidence_refs": len(active.evidence),
            },
            indent=2,
        )
    )
    return 0


def _worker(args: argparse.Namespace) -> int:
    from archproof.bootstrap import create_configured_worker

    worker = create_configured_worker()
    if args.once:
        processed = worker.run_once()
        print("processed" if processed else "idle")
        return 0
    try:
        while True:
            if not worker.run_once():
                time.sleep(args.poll_seconds)
    except KeyboardInterrupt:
        return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="archproof",
        description="Evidence-backed architecture checks for pull requests.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    demo = subparsers.add_parser("demo", help="run the reproducible local vertical slice")
    demo.add_argument("--project-root")
    demo.add_argument("--format", choices=("json", "markdown", "both"), default="markdown")
    demo.add_argument("--output-dir")
    demo.set_defaults(handler=_demo)

    evaluate = subparsers.add_parser("evaluate", help="run the golden evaluation dataset")
    evaluate.add_argument("--project-root")
    evaluate.add_argument(
        "--dataset",
        default="tests/fixtures/golden/dataset.json",
    )
    evaluate.set_defaults(handler=_evaluate)

    seed = subparsers.add_parser(
        "seed-demo-db",
        help="load the demo evidence and approved decision into a migrated database",
    )
    seed.add_argument("--project-root")
    seed.add_argument("--database-url")
    seed.add_argument("--tenant-id", required=True)
    seed.add_argument("--repository-id", required=True)
    seed.add_argument("--approved-by", default="demo-architect")
    seed.set_defaults(handler=_seed_demo_database)

    worker = subparsers.add_parser("worker", help="process queued GitHub pull request jobs")
    worker.add_argument("--once", action="store_true")
    worker.add_argument("--poll-seconds", type=float, default=2.0)
    worker.set_defaults(handler=_worker)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":
    raise SystemExit(main())
