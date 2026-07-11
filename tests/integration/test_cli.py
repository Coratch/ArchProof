from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from archproof.cli import main
from archproof.persistence.database import create_database_engine
from archproof.persistence.models import Base, DecisionRecordRow


def test_demo_cli_writes_json_and_markdown(project_root, tmp_path) -> None:
    output = tmp_path / "demo"

    exit_code = main(
        [
            "demo",
            "--project-root",
            str(project_root),
            "--format",
            "both",
            "--output-dir",
            str(output),
        ]
    )

    assert exit_code == 0
    violation = json.loads((output / "violation.json").read_text())
    insufficient = json.loads((output / "insufficient.json").read_text())
    assert violation["outcome"] == "completed_with_findings"
    assert insufficient["outcome"] == "abstained"
    assert "Evidence:" in (output / "violation.md").read_text()


def test_evaluate_cli_returns_success(project_root, capsys) -> None:
    exit_code = main(
        [
            "evaluate",
            "--project-root",
            str(project_root),
            "--dataset",
            "tests/fixtures/golden/dataset.json",
        ]
    )

    assert exit_code == 0
    assert json.loads(capsys.readouterr().out)["failed"] == 0


def test_demo_cli_rejects_directory_without_fixture(tmp_path) -> None:
    with pytest.raises(SystemExit, match="demo data not found"):
        main(["demo", "--project-root", str(tmp_path)])


def test_seed_demo_database_is_idempotent(project_root, tmp_path, capsys) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'seed.db'}"
    engine = create_database_engine(database_url)
    Base.metadata.create_all(engine)
    args = [
        "seed-demo-db",
        "--project-root",
        str(project_root),
        "--database-url",
        database_url,
        "--tenant-id",
        "github-installation:123",
        "--repository-id",
        "acme/payments-demo",
    ]

    assert main(args) == 0
    first = json.loads(capsys.readouterr().out)
    assert main(args) == 0
    second = json.loads(capsys.readouterr().out)
    assert first == second
    with engine.connect() as connection:
        assert len(connection.execute(select(DecisionRecordRow)).all()) == 1
