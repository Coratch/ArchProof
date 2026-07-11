# Operations guide

This is an MVP runbook. It describes implemented controls and known gaps; it is not an SLO or
production-readiness statement.

## Process topology

- app: FastAPI liveness/readiness and signed GitHub webhook ingress;
- worker: leases durable PostgreSQL jobs, analyzes PRs, and publishes Checks;
- postgres: source snapshots, decisions, analyses, deliveries, jobs, Check mappings, FTS, pgvector;
- OpenAI: optional external Provider; absent for the deterministic local demo.

No Redis, Kafka, Celery, Temporal, Kubernetes, or separate vector service is required.

## Start

~~~bash
cp .env.example .env
docker compose up -d postgres
make migrate
docker compose up -d app worker
~~~

For local processes:

~~~bash
make api
archproof worker --poll-seconds 2
~~~

Migrations are an explicit deployment step. The application does not mutate schema on startup.

## Health

- GET /healthz proves the API process can serve a request.
- GET /readyz runs SELECT 1 against the configured database in the composed application.
- Worker readiness is established by its ability to lease a queued job; external supervisors should
  monitor process state and queue age.

Do not send repository content, keys, full prompts, or tokens to health endpoints.

## Job semantics

1. A valid pull_request delivery is inserted once by delivery ID.
2. A worker atomically leases the oldest eligible job. PostgreSQL uses FOR UPDATE SKIP LOCKED.
3. The lease is 120 seconds; an expired running lease is eligible for reclamation.
4. Attempts are incremented when leased.
5. Exceptions are stored only as the exception class, not the full message.
6. Retries use bounded exponential delay and stop after three attempts.
7. The downstream delivery store, AnalysisRun key, and Check mapping provide additional idempotency.

The queue is intentionally small. It does not yet implement per-tenant concurrency, priority,
dead-letter replay UI, or queue-age metrics.

## Analysis terminal states

| State | Retry by worker? | Publishes Finding? |
| --- | --- | --- |
| completed_with_findings | No | Yes, after evidence gate |
| completed_without_findings | No | No |
| abstained | No | No |
| failed | No automatic analysis retry inside the run | No |
| timed_out | No automatic analysis retry inside the run | No |
| budget_exhausted | No automatic analysis retry inside the run | No |

Transport exceptions fail the job and may retry. A completed AnalysisReport with failed/timed_out/
budget_exhausted is still an authoritative non-Finding result and publishes a neutral Check.

## Budget defaults

- state transitions: 8;
- model calls: 2;
- read-only tool calls: 12;
- input tokens: 30,000;
- output tokens: 4,000;
- wall time: 60 seconds;
- cost: 500,000 micro-USD.

Real OpenAI execution requires configured input and output prices. Unknown cost exhausts the budget
instead of publishing an uncosted result. Recalibrate defaults only with representative evaluation.

## Observability

AnalysisReport persists state events with state/status, elapsed time, reason, and input/output hashes.
When ARCHPROOF_OTEL_ENABLED=true, the bootstrap emits OpenTelemetry spans to the console exporter.
Attributes contain opaque tenant/repository hashes, IDs, counts, outcomes, tokens, cost, and timing.

The implementation deliberately excludes diff text, source content, credentials, complete prompts,
Provider response bodies, and hidden chain-of-thought.

Before a hosted deployment, connect a reviewed OTLP exporter, define retention, and alert on:

- invalid webhook rate;
- oldest queued job age;
- repeated job failures and expired leases;
- abstain rate by non-sensitive slice;
- unsupported Finding count (must remain zero);
- p50/p95 analysis latency, token, and cost;
- cross-tenant isolation test failures;
- database storage and connection saturation.

## Backup and restore

PostgreSQL backups may contain private repository evidence. Encrypt backups, limit operators, define
region/retention, and test restore plus deletion propagation before hosting customer data. The current
repository supplies no cloud-specific backup automation and makes no recovery-time claim.

## Upgrade

1. Read CHANGELOG and ADR changes.
2. Back up the database under the deployment policy.
3. Run CI and the golden evaluation against the target commit.
4. Apply Alembic migrations before starting the new app/worker.
5. Start one worker, verify leasing and a staging Check, then scale.
6. Confirm no increase in unsupported Findings, job failures, or cross-tenant access.

## Failure triage

- 401 webhook: compare raw-body HMAC handling and configured secret; never log the secret/body.
- 422 webhook: inspect payload schema using sanitized metadata.
- 503 webhook integration: GitHub settings are incomplete.
- queued but not processed: check worker process, database, available_at, leased_until, and attempts.
- GitHub HTTP failure: validate App installation, repository access, permission, and API version.
- budget_exhausted: inspect usage counters and configured prices; do not simply remove the cap.
- no_applicable_active_decision: verify tenant/repository, lifecycle, validity, and path scope.
- all_candidates_rejected: inspect machine-readable gate reason, fixed decision version, and diff line.

Security incidents follow [THREAT_MODEL.md](THREAT_MODEL.md) and [SECURITY.md](../SECURITY.md).
