from __future__ import annotations

import re

from archproof.domain.models import (
    AssessmentConclusion,
    CandidateFinding,
    ChangedCode,
    CodeLocation,
    ConflictAssessment,
    DecisionExtractionResult,
    DecisionRecord,
    ExtractedDecision,
    ProviderUsage,
    PullRequestContext,
    Severity,
    SourceSnapshot,
)

_FIELD = re.compile(r"^(Decision|Rationale|Scope|Keywords|Confidence):\s*(.+)$", re.MULTILINE)


class DemoModelProvider:
    """Deterministic provider for the reproducible demo; not a general reviewer."""

    @property
    def name(self) -> str:
        return "demo-deterministic"

    def extract_decisions(self, snapshot: SourceSnapshot) -> DecisionExtractionResult:
        fields = {key: value.strip() for key, value in _FIELD.findall(snapshot.content)}
        statement = fields.get("Decision")
        if not statement:
            return DecisionExtractionResult(
                decisions=(),
                usage=self._usage(snapshot.content, ""),
            )
        title_line = next(
            (
                line.lstrip("# ").strip()
                for line in snapshot.content.splitlines()
                if line.startswith("#")
            ),
            "Imported engineering decision",
        )
        scope = tuple(item.strip() for item in fields.get("Scope", "").split(",") if item.strip())
        keywords = tuple(
            item.strip() for item in fields.get("Keywords", "").split(",") if item.strip()
        )
        extracted = ExtractedDecision(
            title=title_line,
            statement=statement,
            rationale=fields.get("Rationale", "Imported from a versioned engineering source."),
            path_globs=scope,
            keywords=keywords,
            confidence=float(fields.get("Confidence", "0.90")),
        )
        return DecisionExtractionResult(
            decisions=(extracted,),
            usage=self._usage(snapshot.content, extracted.model_dump_json()),
        )

    def assess_conflicts(
        self,
        context: PullRequestContext,
        changed_code: ChangedCode,
        decisions: tuple[DecisionRecord, ...],
    ) -> ConflictAssessment:
        candidates: list[CandidateFinding] = []
        for decision in decisions:
            statement = decision.statement.casefold()
            prohibits_persistence_import = (
                "must not import persistence" in statement or "不得直接导入持久化" in statement
            )
            if not prohibits_persistence_import:
                continue
            for line in changed_code.added_lines:
                normalized = line.content.casefold().strip()
                if "persistence" not in normalized:
                    continue
                if not (normalized.startswith("import ") or normalized.startswith("from ")):
                    continue
                candidates.append(
                    CandidateFinding(
                        decision_id=decision.id,
                        severity=Severity.HIGH,
                        confidence=0.96,
                        summary="HTTP boundary imports persistence directly",
                        explanation=(
                            "The added import couples an HTTP handler to the persistence layer, "
                            "which conflicts with the approved boundary decision."
                        ),
                        affected_files=(line.path,),
                        code_locations=(
                            CodeLocation(
                                path=line.path,
                                line_start=line.line,
                                line_end=line.line,
                            ),
                        ),
                        evidence_refs=tuple(item.evidence_id for item in decision.evidence),
                        suggested_action=(
                            "Call the application service from the HTTP handler and keep "
                            "persistence access behind that service."
                        ),
                    )
                )
        input_text = context.diff + "\n".join(item.statement for item in decisions)
        if candidates:
            conclusion = AssessmentConclusion.FINDING
            reason = "one or more added imports conflict with an approved boundary"
        else:
            conclusion = AssessmentConclusion.NO_CONFLICT
            reason = "the changed lines do not violate the retrieved decision"
        return ConflictAssessment(
            conclusion=conclusion,
            candidates=tuple(candidates),
            reason=reason,
            usage=self._usage(input_text, "\n".join(item.summary for item in candidates)),
        )

    def _usage(self, input_text: str, output_text: str) -> ProviderUsage:
        return ProviderUsage(
            provider=self.name,
            model="deterministic-v1",
            input_tokens=len(input_text.split()),
            output_tokens=len(output_text.split()),
            cost_microusd=0,
            cost_known=True,
        )
