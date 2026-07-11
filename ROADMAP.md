# ArchProof roadmap

Roadmap items are evidence gates, not date promises.

## v0.1 MVP baseline

### Phase 0 — Product and architecture

- [x] Product definition, scope, and MVP acceptance.
- [x] Initial modular-monolith architecture.
- [x] Persistent PROJECT_CONTEXT.
- [x] Bounded Agent Loop ADR.

### Phase 1 — Local vertical slice

- [x] Import sample ADR and historical PR evidence.
- [x] Produce and human-approve a candidate DecisionRecord.
- [x] Six-state bounded review.
- [x] Evidence-gated Finding at an exact added line.
- [x] Evidence-insufficient abstention.
- [x] JSON/Markdown output and ten-minute demo.
- [x] Four-case golden dataset and automated tests.

### Phase 2 — GitHub workflow

- [x] HMAC-SHA256 webhook validation.
- [x] GitHub App RS256 JWT and repository-scoped installation token.
- [x] Durable delivery/job idempotency and bounded retry worker.
- [x] PR diff retrieval.
- [x] Non-blocking GitHub Check publication.
- [x] Controlled HTTP and API integration tests.

### Phase 3 — Persistence, retrieval, and hosted boundaries

- [x] SQLAlchemy/Alembic model and migration.
- [x] PostgreSQL FTS + pgvector retrieval path and indexes.
- [x] Tenant/repository filtering and isolation tests.
- [x] Persistent AnalysisRun, delivery, job, and Check mappings.
- [x] Data deletion/retention operations.
- [x] OpenTelemetry-safe state and analysis metadata.
- [x] Docker Compose app/worker/PostgreSQL topology.

### Phase 4 — Evaluation and open-source readiness

- [x] Truthful evaluation method and committed result.
- [x] Threat model, operations, data lifecycle, and GitHub App setup.
- [x] README, architecture diagrams, and generated demo GIF.
- [x] License, contributing, conduct, security, changelog, issue/PR templates.
- [x] Ruff, mypy, coverage, SQLite migrations, PostgreSQL CI service, and reproducible demo in CI.

## Next: real-world quality evidence

Before any hosted or blocking claim:

- build an adjudicated multi-repository dataset with precision, recall, calibration, and abstention;
- add adversarial prompt-injection and evidence-tampering cases;
- stage a real GitHub App installation and OpenAI Provider run;
- measure PostgreSQL p50/p95 retrieval and queue behavior at defined repository sizes;
- establish data retention/deletion SLOs and database RLS;
- define authentication/authorization for human decision curation;
- add language-aware symbols only where evaluation proves path/line analysis is insufficient.

## Scale triggers

Do not add Redis, Kafka, a separate vector store, Temporal, microservices, or Kubernetes because they
look mature. Open an ADR only when traces show a concrete queue, durability, scaling, latency, or
fault-isolation requirement that PostgreSQL and the modular monolith cannot meet.

## Product expansion candidates

These are not committed:

- real GitHub-native evidence ingestion for ADR/Issue/PR/Review sources;
- a minimal human decision-approval UI;
- repository policy packs and decision ownership;
- additional Git hosts;
- language-server/tree-sitter symbol analysis;
- opt-in blocking mode after quality and operational gates;
- hosted control plane.
