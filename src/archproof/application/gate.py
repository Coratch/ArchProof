from __future__ import annotations

from dataclasses import dataclass

from archproof.application.retrieval import path_matches
from archproof.domain.ids import stable_id
from archproof.domain.models import (
    CandidateFinding,
    ChangedCode,
    DecisionRecord,
    PullRequestContext,
    ReviewFinding,
)


@dataclass(frozen=True)
class GateResult:
    findings: tuple[ReviewFinding, ...]
    rejection_reasons: tuple[str, ...]


class FindingEvidenceGate:
    def __init__(self, *, minimum_confidence: float = 0.70) -> None:
        self._minimum_confidence = minimum_confidence

    def verify(
        self,
        *,
        analysis_id: str,
        analysis_version: str,
        context: PullRequestContext,
        changed_code: ChangedCode,
        decisions: tuple[DecisionRecord, ...],
        candidates: tuple[CandidateFinding, ...],
    ) -> GateResult:
        by_id = {item.id: item for item in decisions}
        changed_lines = {
            (line.path, line.line)
            for changed_file in changed_code.files
            for line in changed_file.added_lines
        }
        changed_paths = changed_code.affected_files
        findings: list[ReviewFinding] = []
        rejected: list[str] = []

        for candidate in candidates:
            decision = by_id.get(candidate.decision_id)
            if decision is None:
                rejected.append(f"{candidate.decision_id}: decision_not_retrieved")
                continue
            if decision.tenant_id != context.tenant_id:
                rejected.append(f"{candidate.decision_id}: tenant_mismatch")
                continue
            if decision.repository_id != context.repository_id:
                rejected.append(f"{candidate.decision_id}: repository_mismatch")
                continue
            if not decision.is_effective_at(context.observed_at):
                rejected.append(f"{candidate.decision_id}: decision_not_effective")
                continue
            if not path_matches(decision, changed_paths):
                rejected.append(f"{candidate.decision_id}: scope_mismatch")
                continue
            if candidate.confidence < self._minimum_confidence:
                rejected.append(f"{candidate.decision_id}: confidence_below_threshold")
                continue
            if not set(candidate.affected_files).issubset(set(changed_paths)):
                rejected.append(f"{candidate.decision_id}: affected_file_not_changed")
                continue
            locations_valid = all(
                location.side == "RIGHT"
                and all(
                    (location.path, line_number) in changed_lines
                    for line_number in range(location.line_start, location.line_end + 1)
                )
                for location in candidate.code_locations
            )
            if not locations_valid:
                rejected.append(f"{candidate.decision_id}: code_location_not_in_diff")
                continue
            evidence_by_id = {item.evidence_id: item for item in decision.evidence}
            if not set(candidate.evidence_refs).issubset(evidence_by_id):
                rejected.append(f"{candidate.decision_id}: evidence_not_on_decision")
                continue
            evidence = tuple(evidence_by_id[item] for item in candidate.evidence_refs)
            if any(not item.content_hash or not item.url for item in evidence):
                rejected.append(f"{candidate.decision_id}: evidence_incomplete")
                continue

            findings.append(
                ReviewFinding(
                    finding_id=stable_id(
                        "finding",
                        analysis_id,
                        decision.id,
                        *(
                            f"{loc.path}:{loc.line_start}:{loc.line_end}"
                            for loc in candidate.code_locations
                        ),
                    ),
                    analysis_id=analysis_id,
                    decision_id=decision.id,
                    decision_version=decision.version,
                    severity=candidate.severity,
                    confidence=candidate.confidence,
                    summary=candidate.summary,
                    explanation=candidate.explanation,
                    affected_files=candidate.affected_files,
                    code_locations=candidate.code_locations,
                    evidence_refs=evidence,
                    suggested_action=candidate.suggested_action,
                    analysis_version=analysis_version,
                )
            )
        return GateResult(findings=tuple(findings), rejection_reasons=tuple(rejected))
