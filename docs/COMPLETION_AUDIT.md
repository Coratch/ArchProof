# Phase 0–4 completion audit

- Audit date: 2026-07-11
- Scope: the objectives and acceptance criteria in PRODUCT, ARCHITECTURE, PROJECT_CONTEXT, and the
  original Phase 0–4 plan
- Evidence standard: current files plus executable local commands; plans and file names alone are not
  treated as proof

## Verification run

The final comprehensive run used Python 3.12.8 and a temporary real PostgreSQL 18 + pgvector 0.8.5:

~~~text
make check
Ruff check: passed
Ruff format --check: passed
mypy strict: 40 source files passed
pytest: 51 passed
coverage: 88.19% (required 85%)
PostgreSQL/pgvector marked test: passed
golden dataset: 4/4 passed, unsupported findings 0
~~~

Alembic upgraded a real PostgreSQL database and created the vector extension, GIN FTS index, and HNSW
vector index. The PostgreSQL test then executed an embedding-backed cosine + FTS query, verified both
index names, and verified that a wrong tenant returns no decision. The first run exposed a tuple/list
pgvector binding defect; the code was corrected and the same test passed.

The initial public commit `71777b8` also passed
[GitHub Actions run 29156855031](https://github.com/Coratch/ArchProof/actions/runs/29156855031):
PostgreSQL 16 migration, lint, strict type checking, the full test suite, demo reproduction, and the
golden evaluation all completed successfully.

## MVP acceptance

| Requirement | Evidence | Result |
| --- | --- | --- |
| Import sample ADR and historical PR | examples/demo/sources; DecisionImportService; merge test | Proven |
| Generate candidate DecisionRecord with original evidence | importer, deterministic extraction, domain tests | Proven |
| Simulate human approval | DecisionCurationService; active v2 test | Proven |
| Violating diff produces Finding | violation.diff; demo and golden positive case | Proven |
| Finding includes exact code and evidence | src/payments/http.py:2, two EvidenceRefs/URLs, gate tests | Proven |
| Insufficient evidence produces no warning | insufficient.diff -> abstained, zero model calls/findings | Proven |
| JSON and Markdown | renderer tests and .artifacts demo command | Proven |
| Automated core tests | 51 passing tests | Proven |
| Small golden evaluation | versioned four-case dataset and machine-readable result | Proven |
| README demo in about ten minutes | clean Python 3.12 venv instructions; editable install and make demo executed | Proven locally |

## Phase 0

| Deliverable | Evidence | Result |
| --- | --- | --- |
| Product description | docs/PRODUCT.md | Complete |
| Persistent project context | docs/PROJECT_CONTEXT.md | Complete and updated |
| Initial/current architecture | docs/ARCHITECTURE.md | Complete and reconciled with implementation |
| Agent Loop technical ADR | ADR 0001 | Accepted |

## Phase 1

| Deliverable | Evidence | Result |
| --- | --- | --- |
| Domain models/invariants | domain/models.py validation and lifecycle tests | Proven |
| Six-state bounded loop | orchestrator events exactly match six states | Proven |
| Tool/model/token/time/cost limits | AnalysisBudget/BudgetTracker and failure tests | Proven |
| Evidence gate | positive, fake line, fake evidence, and tenant negative tests | Proven |
| Idempotency/replay identity | stable key and repeated-analysis equality test | Proven |
| One complete real Provider adapter | OpenAI Responses/Embeddings HTTP adapter and controlled tests | Implemented/tested without paid call |
| Offline demo Provider | explicitly scoped deterministic behavior | Proven |

## Phase 2

| Deliverable | Evidence | Result |
| --- | --- | --- |
| GitHub webhook signature | valid/invalid HMAC tests before payload parsing | Proven |
| Minimal App auth | RS256 claims and repository-scoped token request test | Proven |
| Durable idempotent ingress | analysis_jobs unique delivery and dispatcher tests | Proven |
| Background worker | lease, retry, sanitize, complete tests | Proven |
| PR diff | GitHub Accept header and response test | Proven with controlled HTTP |
| Non-blocking Check | neutral finding payload and external_id test | Proven with controlled HTTP |
| Delivery/analysis/check dedupe | service and persistent store tests | Proven |

No live GitHub installation is claimed. Staging is a post-v0.1 operational validation, documented in
GITHUB_APP_SETUP and PROJECT_CONTEXT.

## Phase 3

| Deliverable | Evidence | Result |
| --- | --- | --- |
| SQLAlchemy/Alembic | SQLite round-trip and real PostgreSQL upgrade | Proven |
| PostgreSQL FTS + pgvector | real query and index test | Proven |
| Tenant isolation | in-memory, SQLite, and real PostgreSQL wrong-tenant tests | Proven |
| Persistent analyses/jobs/checks | repository and job tests | Proven |
| Data lifecycle | repository deletion preserves second tenant; retention tests | Proven |
| OpenTelemetry-safe metadata | in-memory exporter attributes test | Proven |
| Docker Compose topology | parsed Compose file with app/worker/pgvector DB | Configuration present; Docker not installed locally |

## Phase 4

| Deliverable | Evidence | Result |
| --- | --- | --- |
| README and architecture diagram | README.md, docs/ARCHITECTURE.md | Complete |
| Reproducible demo and GIF | make demo; docs/assets/demo.gif generated from reports and visually checked | Proven |
| Threat model | docs/THREAT_MODEL.md mapped to tests/residual risk | Complete |
| Evaluation method/result | docs/EVALUATION.md and evaluation-results.json | Complete, limitations explicit |
| Roadmap/project memory | ROADMAP.md and PROJECT_CONTEXT.md | Complete |
| Contribution/security/conduct | CONTRIBUTING, SECURITY, CODE_OF_CONDUCT | Complete |
| License/changelog | Apache-2.0 LICENSE and CHANGELOG | Complete |
| CI and templates | GitHub Actions run 29156855031, Dependabot, Issue/PR templates | Proven remotely; configuration also parsed locally |
| Quantified quality/cost/latency | precision/recall/accuracy on 1 positive + 3 negatives, cost, latency | Measured; synthetic limitation explicit |

The canonical public repository is
[Coratch/ArchProof](https://github.com/Coratch/ArchProof), with the implementation history on `master`.
No tag, release, star, or adoption claim is made by this Phase 0–4 audit.

## Security requirements

| Requirement | Evidence | Result |
| --- | --- | --- |
| Webhook authentication | HMAC implementation/tests | Proven |
| Least privilege | token request contains only pull_requests read/checks write | Proven |
| Prompt injection boundary | untrusted JSON framing, no tools/store=false test | Proven structurally |
| Tool allowlist | model Provider sends no tools; application owns three read operations | Proven |
| Tenant separation | storage/retrieval/deletion tests, including real PostgreSQL | Proven at application/query layer |
| Secret redaction | sanitized GitHub/OpenAI/job errors and safe OTel attributes | Proven for implemented paths |
| Evidence integrity | version, URL, locator, SHA-256 and subset gates | Proven |
| No model writes | CandidateFinding only; Check adapter after gate | Proven |
| Retention/deletion boundary | DataLifecycleService and policy document | Proven locally |

PostgreSQL RLS, hosted identity/authorization, backups, quotas, live adversarial model behavior, and
deletion SLOs are explicitly outside the local v0.1 Phase 0–4 implementation claim.

## Audit conclusion

Every named Phase 0–4 artifact and local MVP acceptance criterion has current implementation evidence.
The repository supports the complete local vertical path, the GitHub queue/worker/check path through
controlled adapters, and a real PostgreSQL/pgvector path. External staging, broad real-model quality,
and hosted production controls remain documented next-stage work and are not represented as complete.
