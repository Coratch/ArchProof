# ADR 0002: Use PostgreSQL for hybrid retrieval and durable jobs

- Status: Accepted
- Date: 2026-07-11

## Context

The MVP needs transactional DecisionRecord state, tenant filters, keyword/full-text retrieval,
optional embeddings, webhook/job idempotency, and short durable work. There is no measured scale or
workflow complexity that justifies separate vector, cache, queue, or workflow products.

## Options

1. PostgreSQL + built-in full-text + pgvector + a lease table.
2. PostgreSQL plus a managed vector database and Redis queue.
3. Elasticsearch/OpenSearch plus PostgreSQL and a queue.
4. Temporal or Celery for work orchestration.

## Decision

Use PostgreSQL as the single durable dependency for the MVP:

- transactional JSON-backed domain records through SQLAlchemy/Alembic;
- tenant/repository/status/validity predicates before ranking;
- to_tsvector/plainto_tsquery rank and optional pgvector cosine distance;
- GIN full-text and HNSW vector indexes;
- analysis_jobs with unique delivery ID, queued/running/completed/failed state, leases,
  FOR UPDATE SKIP LOCKED, bounded retries, and sanitized errors.

SQLite remains a local migration/repository test path, not a claim of equivalent search semantics.
CI runs the PostgreSQL-specific test against a pgvector service.

## Consequences

Positive:

- one operational datastore and one transaction boundary;
- tenant filters are visible in queries;
- webhook acceptance is fast and jobs survive process restarts;
- no premature queue/vector infrastructure.

Negative:

- PostgreSQL handles both transactional and search load;
- lease queues require careful concurrency/age monitoring;
- vector dimension and index migrations require coordination;
- SQLite cannot validate the PostgreSQL ranking branch.

## Revisit when

- measured queue latency/lock contention violates a defined SLO;
- workloads require long pauses, compensation, or cross-day human tasks;
- retrieval quality/scale tests show PostgreSQL cannot meet defined targets;
- independent scaling or fault isolation has measured value exceeding operational cost.

At that point, compare specific alternatives with production traces and evaluation data.
