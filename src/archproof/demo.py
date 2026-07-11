from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from archproof.application.decisions import DecisionCurationService
from archproof.application.importer import DecisionImportService
from archproof.application.orchestrator import PullRequestReviewOrchestrator
from archproof.application.repositories import (
    InMemoryAnalysisRepository,
    InMemoryDecisionRepository,
    InMemorySourceRepository,
)
from archproof.application.retrieval import InMemoryHybridDecisionRetriever
from archproof.domain.models import (
    AnalysisReport,
    DecisionRecord,
    PullRequestContext,
    SourceDocument,
    SourceType,
)
from archproof.providers.demo import DemoModelProvider

TENANT_ID = "acme"
REPOSITORY_ID = "acme/payments-demo"
APPROVED_AT = datetime(2026, 1, 1, tzinfo=UTC)
OBSERVED_AT = datetime(2026, 1, 2, tzinfo=UTC)


class DemoRuntime:
    def __init__(
        self,
        project_root: Path,
        *,
        tenant_id: str = TENANT_ID,
        repository_id: str = REPOSITORY_ID,
    ) -> None:
        self.project_root = project_root
        self.tenant_id = tenant_id
        self.repository_id = repository_id
        self.sources = InMemorySourceRepository()
        self.decisions = InMemoryDecisionRepository()
        self.analyses = InMemoryAnalysisRepository()
        self.provider = DemoModelProvider()
        self.curation = DecisionCurationService(self.decisions)
        self.orchestrator = PullRequestReviewOrchestrator(
            provider=self.provider,
            retriever=InMemoryHybridDecisionRetriever(self.decisions),
            analyses=self.analyses,
        )

    def import_and_approve(self) -> DecisionRecord:
        documents = demo_documents(
            self.project_root,
            tenant_id=self.tenant_id,
            repository_id=self.repository_id,
        )
        candidates = DecisionImportService(
            provider=self.provider,
            sources=self.sources,
            decisions=self.decisions,
        ).import_documents(documents)
        if len(candidates) != 1:
            raise RuntimeError(f"demo expected one merged candidate, got {len(candidates)}")
        return self.curation.approve(
            candidates[0],
            approved_by="demo-architect",
            at=APPROVED_AT,
        )

    def review_diff(
        self,
        diff_path: Path,
        *,
        pull_request_number: int,
        head_sha: str,
    ) -> AnalysisReport:
        return self.orchestrator.review(
            PullRequestContext(
                tenant_id=self.tenant_id,
                repository_id=self.repository_id,
                pull_request_number=pull_request_number,
                head_sha=head_sha,
                title=diff_path.stem,
                diff=diff_path.read_text(encoding="utf-8"),
                observed_at=OBSERVED_AT,
            )
        )


def demo_documents(
    project_root: Path,
    *,
    tenant_id: str = TENANT_ID,
    repository_id: str = REPOSITORY_ID,
) -> tuple[SourceDocument, ...]:
    source_dir = project_root / "examples" / "demo" / "sources"
    return (
        SourceDocument(
            tenant_id=tenant_id,
            repository_id=repository_id,
            source_type=SourceType.ADR,
            source_id="docs/adr/0001-http-persistence-boundary.md",
            version="1111111111111111111111111111111111111111",
            url=(
                f"https://github.com/{repository_id}/blob/"
                "1111111111111111111111111111111111111111/"
                "docs/adr/0001-http-persistence-boundary.md"
            ),
            locator="lines 1-12",
            content=(source_dir / "adr-0001-http-persistence-boundary.md").read_text(
                encoding="utf-8"
            ),
        ),
        SourceDocument(
            tenant_id=tenant_id,
            repository_id=repository_id,
            source_type=SourceType.PULL_REQUEST,
            source_id="pull/17",
            version="2222222222222222222222222222222222222222",
            url=f"https://github.com/{repository_id}/pull/17",
            locator="review resolution",
            content=(source_dir / "pr-0017-review.md").read_text(encoding="utf-8"),
        ),
    )


def run_demo(project_root: Path) -> tuple[AnalysisReport, AnalysisReport]:
    runtime = DemoRuntime(project_root)
    runtime.import_and_approve()
    diff_dir = project_root / "examples" / "demo" / "diffs"
    violation = runtime.review_diff(
        diff_dir / "violation.diff",
        pull_request_number=42,
        head_sha="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    )
    insufficient = runtime.review_diff(
        diff_dir / "insufficient.diff",
        pull_request_number=43,
        head_sha="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    )
    return violation, insufficient
