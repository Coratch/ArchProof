from __future__ import annotations

import fnmatch
import re
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, sessionmaker

from archproof.application.ports import EmbeddingProvider
from archproof.domain.models import DecisionRecord, DecisionStatus, PullRequestContext
from archproof.persistence.models import DecisionRecordRow

_TERM = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{2,}")


class SqlAlchemyHybridDecisionRetriever:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        *,
        embeddings: EmbeddingProvider | None = None,
    ) -> None:
        self._sessions = sessions
        self._embeddings = embeddings

    def retrieve(
        self,
        context: PullRequestContext,
        changed_paths: tuple[str, ...],
        query_text: str,
        *,
        limit: int = 10,
    ) -> tuple[DecisionRecord, ...]:
        now = context.observed_at
        with self._sessions() as session:
            dialect = session.get_bind().dialect.name
            rows = self._ranked_rows(
                session,
                dialect=dialect,
                tenant_id=context.tenant_id,
                repository_id=context.repository_id,
                now=now,
                query_text=query_text,
                limit=max(limit * 5, limit),
            )
        decisions = [DecisionRecord.model_validate(row.payload) for row in rows]
        scoped = [
            decision
            for decision in decisions
            if not decision.scope.path_globs
            or any(
                fnmatch.fnmatch(path, pattern)
                for path in changed_paths
                for pattern in decision.scope.path_globs
            )
        ]
        if dialect != "postgresql":
            terms = {term.casefold() for term in _TERM.findall(query_text)}
            scoped.sort(
                key=lambda item: (
                    -len(
                        terms
                        & {
                            term.casefold()
                            for term in _TERM.findall(
                                f"{item.title} {item.statement} {item.rationale}"
                            )
                        }
                    )
                )
            )
        return tuple(scoped[:limit])

    def _ranked_rows(
        self,
        session: Session,
        *,
        dialect: str,
        tenant_id: str,
        repository_id: str,
        now: datetime,
        query_text: str,
        limit: int,
    ) -> list[DecisionRecordRow]:
        statement = select(DecisionRecordRow).where(
            DecisionRecordRow.tenant_id == tenant_id,
            DecisionRecordRow.repository_id == repository_id,
            DecisionRecordRow.status == DecisionStatus.ACTIVE.value,
            or_(DecisionRecordRow.valid_from.is_(None), DecisionRecordRow.valid_from <= now),
            or_(DecisionRecordRow.valid_to.is_(None), DecisionRecordRow.valid_to > now),
        )
        if dialect == "postgresql":
            safe_query = " ".join(_TERM.findall(query_text)[:200]) or "architecture"
            vector = None
            if self._embeddings is not None:
                vector = list(self._embeddings.embed((safe_query,))[0])
            rank = func.ts_rank_cd(
                func.to_tsvector("simple", DecisionRecordRow.search_text),
                func.plainto_tsquery("simple", safe_query),
            )
            if vector is not None:
                distance = DecisionRecordRow.embedding.cosine_distance(vector)
                statement = statement.order_by(distance.asc().nullslast(), rank.desc())
            else:
                statement = statement.order_by(rank.desc(), DecisionRecordRow.decision_id)
        else:
            statement = statement.order_by(DecisionRecordRow.decision_id)
        return list(session.scalars(statement.limit(limit)).all())
