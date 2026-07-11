from __future__ import annotations

from archproof.demo import run_demo
from archproof.domain.models import AnalysisOutcome
from archproof.evaluation import evaluate_dataset


def test_reproducible_demo_has_finding_and_abstention(project_root) -> None:
    finding, abstention = run_demo(project_root)

    assert finding.outcome is AnalysisOutcome.COMPLETED_WITH_FINDINGS
    assert len(finding.findings) == 1
    assert abstention.outcome is AnalysisOutcome.ABSTAINED
    assert abstention.findings == ()


def test_golden_dataset_passes_without_unsupported_findings(project_root) -> None:
    result = evaluate_dataset(
        project_root,
        project_root / "tests/fixtures/golden/dataset.json",
    )

    assert result["cases"] == 4
    assert result["passed"] == 4
    assert result["failed"] == 0
    assert result["unsupported_findings"] == 0
    assert result["total_cost_microusd"] == 0
    assert result["finding_precision"] == 1.0
    assert result["finding_recall"] == 1.0
    assert result["confusion_counts"] == {
        "true_positive": 1,
        "false_positive": 0,
        "false_negative": 0,
        "true_negative": 3,
    }
