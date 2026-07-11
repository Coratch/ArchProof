from __future__ import annotations

from pathlib import Path

import pytest

from archproof.demo import DemoRuntime


@pytest.fixture
def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


@pytest.fixture
def demo_runtime(project_root: Path) -> DemoRuntime:
    runtime = DemoRuntime(project_root)
    runtime.import_and_approve()
    return runtime
