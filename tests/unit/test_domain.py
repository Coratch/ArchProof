from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from archproof.application.decisions import DecisionCurationService
from archproof.application.repositories import InMemoryDecisionRepository
from archproof.domain.errors import InvalidTransitionError
from archproof.domain.models import DecisionStatus


def test_imported_candidate_is_merged_and_approved(demo_runtime) -> None:
    decisions = demo_runtime.decisions.list_for_repository("acme", "acme/payments-demo")

    assert len(decisions) == 1
    decision = decisions[0]
    assert decision.status is DecisionStatus.ACTIVE
    assert decision.version == 2
    assert len(decision.evidence) == 2
    assert decision.approved_by == "demo-architect"
    assert decision.is_effective_at(datetime(2026, 1, 2, tzinfo=UTC))


def test_active_decision_requires_approval_metadata(demo_runtime) -> None:
    active = demo_runtime.decisions.list_for_repository("acme", "acme/payments-demo")[0]
    data = active.model_dump()
    data.update({"approved_by": None, "approved_at": None})

    with pytest.raises(ValidationError, match="approver metadata"):
        type(active).model_validate(data)


def test_decision_lifecycle_reject_deprecate_and_supersede(project_root) -> None:
    source_runtime = __import__("archproof.demo", fromlist=["DemoRuntime"]).DemoRuntime(
        project_root
    )
    candidate = source_runtime.import_and_approve()
    service = source_runtime.curation

    deprecated = service.deprecate(candidate, reviewed_by="alice", note="obsolete")
    assert deprecated.status is DecisionStatus.DEPRECATED
    assert not deprecated.is_effective_at(datetime.now(UTC))

    with pytest.raises(InvalidTransitionError):
        service.deprecate(deprecated, reviewed_by="alice", note="again")

    second_runtime = __import__("archproof.demo", fromlist=["DemoRuntime"]).DemoRuntime(
        project_root
    )
    active = second_runtime.import_and_approve()
    superseded = second_runtime.curation.supersede(
        active,
        successor_id="decision_successor",
        reviewed_by="bob",
    )
    assert superseded.status is DecisionStatus.SUPERSEDED
    assert superseded.superseded_by == "decision_successor"


def test_candidate_rejection_requires_note(demo_runtime) -> None:
    active = demo_runtime.decisions.list_for_repository("acme", "acme/payments-demo")[0]
    data = active.model_dump()
    data.update(
        {
            "status": DecisionStatus.CANDIDATE,
            "approved_by": None,
            "approved_at": None,
            "valid_from": None,
            "version": 1,
        }
    )
    candidate = type(active).model_validate(data)
    repository = InMemoryDecisionRepository()
    repository.save(candidate)
    rejected = DecisionCurationService(repository).reject(
        candidate,
        reviewed_by="reviewer",
        note="not an architectural decision",
    )
    assert rejected.status is DecisionStatus.REJECTED
    assert "reviewer" in (rejected.review_note or "")


def test_validity_window_must_be_ordered(demo_runtime) -> None:
    active = demo_runtime.decisions.list_for_repository("acme", "acme/payments-demo")[0]
    data = active.model_dump()
    start = datetime.now(UTC)
    data.update({"valid_from": start, "valid_to": start - timedelta(seconds=1)})

    with pytest.raises(ValidationError, match="valid_to"):
        type(active).model_validate(data)
