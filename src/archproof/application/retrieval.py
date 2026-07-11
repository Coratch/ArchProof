from __future__ import annotations

import fnmatch
import re
from datetime import datetime

from archproof.application.ports import DecisionRepository
from archproof.domain.models import DecisionRecord, PullRequestContext

_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{2,}")


def path_matches(decision: DecisionRecord, changed_paths: tuple[str, ...]) -> bool:
    patterns = decision.scope.path_globs
    if not patterns:
        return True
    return any(fnmatch.fnmatch(path, pattern) for path in changed_paths for pattern in patterns)


class InMemoryHybridDecisionRetriever:
    def __init__(self, repository: DecisionRepository) -> None:
        self._repository = repository

    def retrieve(
        self,
        context: PullRequestContext,
        changed_paths: tuple[str, ...],
        query_text: str,
        *,
        limit: int = 10,
    ) -> tuple[DecisionRecord, ...]:
        decisions = self._repository.list_for_repository(
            context.tenant_id,
            context.repository_id,
        )
        query_terms = {term.casefold() for term in _WORD.findall(query_text)}
        ranked: list[tuple[float, DecisionRecord]] = []
        for decision in decisions:
            if not decision.is_effective_at(context.observed_at):
                continue
            if not path_matches(decision, changed_paths):
                continue
            decision_terms = {
                term.casefold()
                for term in _WORD.findall(
                    " ".join(
                        (
                            decision.title,
                            decision.statement,
                            decision.rationale,
                            *decision.scope.keywords,
                            *decision.scope.symbols,
                        )
                    )
                )
            }
            overlap = len(query_terms & decision_terms)
            path_score = 10.0 if decision.scope.path_globs else 2.0
            ranked.append((path_score + float(overlap), decision))
        ranked.sort(key=lambda pair: (-pair[0], pair[1].id))
        return tuple(item for _, item in ranked[:limit])


def decision_effective_at(decision: DecisionRecord, when: datetime) -> bool:
    return decision.is_effective_at(when)
