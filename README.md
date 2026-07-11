# ArchProof

> Evidence-backed architecture checks for every pull request.

[![CI](https://github.com/Coratch/ArchProof/actions/workflows/ci.yml/badge.svg)](https://github.com/Coratch/ArchProof/actions/workflows/ci.yml)

ArchProof turns ADRs, historical pull requests, review comments, issues, and engineering documents
into human-approved DecisionRecords. It then checks a new pull request against the relevant active
decisions. Every published finding must identify the changed line, the exact decision version, and
the original evidence. When that chain cannot be proved, ArchProof abstains.

![ArchProof reproducible local demo](docs/assets/demo.gif)

## Status

Version 0.1 is an executable MVP, not a production-readiness claim. The repository contains:

- a reproducible offline vertical slice with ADR and historical-PR evidence;
- candidate extraction, simulated human approval, and versioned decision lifecycle;
- a bounded six-state review loop with time, tool, model, token, and cost budgets;
- deterministic evidence gates and JSON/Markdown output;
- an OpenAI Responses API Provider using Structured Outputs, with no model-side tools;
- GitHub App webhook verification, installation authentication, PR diff retrieval, delivery
  idempotency, and non-blocking Checks;
- SQLAlchemy/Alembic persistence, tenant-scoped repositories, PostgreSQL full-text plus pgvector
  retrieval, and data deletion operations;
- OpenTelemetry-safe state/run metadata;
- automated tests, CI, and a small golden evaluation dataset.

It does not yet establish real-world model accuracy, hosted-service SLOs, or broad language/repository
coverage. See [known limits](docs/PROJECT_CONTEXT.md).

## Why this is different

ArchProof is not a general code-quality reviewer and it does not treat retrieved text as a rule.

1. Source material becomes a candidate decision with immutable evidence references.
2. A human must approve the candidate before it becomes an active constraint.
3. Retrieval hard-filters tenant, repository, status, and validity before ranking.
4. The model may only propose a CandidateFinding from supplied decisions and changed lines.
5. Deterministic gates verify scope, diff location, decision version, confidence, and evidence IDs.
6. Unverified candidates never reach GitHub.

The model cannot merge, commit, label, browse arbitrary URLs, query the database, or call GitHub.

## Ten-minute local demo

Requirements: Python 3.12 and Git.

~~~bash
git clone https://github.com/Coratch/ArchProof.git archproof
cd archproof
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
make demo
~~~

The command writes JSON and Markdown to .artifacts/demo and exits non-zero unless:

- violation.diff produces exactly one high-confidence Finding at
  src/payments/http.py:2 with both ADR and historical-PR evidence;
- insufficient.diff produces zero findings and an abstained outcome.

Run the full local quality gate:

~~~bash
make check
~~~

This runs Ruff, mypy, pytest, coverage enforcement, and the golden evaluation.

## Example finding

~~~text
Outcome: completed_with_findings
Severity: high (confidence 0.96)
Code: src/payments/http.py:2
Decision: HTTP handlers must not import persistence modules directly.
Evidence:
  - ADR 0001 at a fixed commit
  - PR 17 review resolution
Suggested action: access persistence through the application service.
~~~

The Markdown renderer emits navigable source URLs. JSON includes stable evidence IDs, fixed versions,
content hashes, code locations, budget usage, and state-event digests.

## Architecture

~~~mermaid
flowchart LR
    CLI["Local CLI / fixtures"]
    GH["GitHub App + signed webhook"]
    Import["Evidence import + human curation"]
    Review["Bounded review orchestrator"]
    Gate["Deterministic evidence gate"]
    Output["JSON / Markdown / neutral Check"]
    PG["PostgreSQL FTS + pgvector"]
    Model["ModelProvider"]

    CLI --> Import
    GH --> Review
    Import --> PG
    Review --> PG
    Review -->|"structured request; no tools"| Model
    Review --> Gate
    Gate --> Output
    Output --> GH
~~~

The implementation is a modular monolith. Domain models do not depend on FastAPI, GitHub, SQLAlchemy,
or a model SDK. See [the detailed architecture](docs/ARCHITECTURE.md) and
[ADR 0001](docs/adr/0001-bounded-in-house-agent-loop.md).

## GitHub App path

1. Start PostgreSQL and apply migrations:

~~~bash
cp .env.example .env
docker compose up -d postgres
make migrate
~~~

2. Create a GitHub App with Pull requests: read and Checks: write, subscribe to pull_request, and
   configure a webhook secret. Follow [GitHub App setup](docs/GITHUB_APP_SETUP.md).
3. Put the App client ID, PEM path, and webhook secret in .env.
4. Seed the reproducible decision for an installation/repository:

~~~bash
archproof seed-demo-db \
  --tenant-id github-installation:123456 \
  --repository-id owner/repository
~~~

5. Start the API:

~~~bash
make api
archproof worker --poll-seconds 2
~~~

The Check conclusion is success only for a completed no-conflict result. Findings, abstentions, and
analysis failures use neutral, so ArchProof does not block merging in the MVP.

## OpenAI Provider

The real Provider calls POST /v1/responses with a strict JSON schema and store=false, and uses
POST /v1/embeddings for optional pgvector ranking. The current default model alias is configurable.
Tests use HTTP transports and never call a paid API.

Set an API key only when opting into real model calls. Because prices change, ArchProof does not
hard-code a cost table: configure the current input/output price in micro-US dollars per million
tokens. Startup fails if an API key is present without both values, preserving the cost-budget
invariant. Verify current API and pricing details in the
[OpenAI developer documentation](https://developers.openai.com/api/docs/guides/structured-outputs).

## Evaluation

The committed golden dataset contains four synthetic cases: violation, compatible change,
insufficient evidence, and deprecated decision. The latest committed offline run:

| Measure | Result |
| --- | ---: |
| Cases passed | 4 / 4 |
| Finding precision / recall | 1.0 / 1.0 (one positive case) |
| Case classification accuracy | 1.0 (four synthetic cases) |
| Unsupported findings | 0 |
| Abstain rate | 50% |
| Mean in-process latency | 0.226 ms |
| Provider cost | 0 micro-USD |

These numbers validate deterministic plumbing only. They do not measure real-model accuracy or
network/database latency. See [evaluation method and limitations](docs/EVALUATION.md) and the
[machine-readable result](docs/evaluation-results.json).

## Security boundaries

- GitHub webhooks use HMAC-SHA256 before JSON parsing.
- App JWTs use RS256 with a short expiry; installation tokens are repository-scoped and never
  assumed to have a fixed length.
- Source text and code are marked untrusted; the Provider receives no credentials or tools.
- Every repository/storage/retrieval operation carries tenant_id and repository_id.
- Logs/traces contain IDs, hashes, counts, budgets, outcomes, and timing—not code, credentials,
  complete prompts, or hidden chain-of-thought.
- Repository deletion removes decisions, evidence snapshots, analysis runs, and Check mappings
  within the selected tenant/repository.

Read the [threat model](docs/THREAT_MODEL.md), [security policy](SECURITY.md), and
[data lifecycle](docs/DATA_LIFECYCLE.md) before deploying.

## Project documentation

- [Product definition](docs/PRODUCT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Persistent project context](docs/PROJECT_CONTEXT.md)
- [GitHub App setup](docs/GITHUB_APP_SETUP.md)
- [Operations](docs/OPERATIONS.md)
- [Evaluation](docs/EVALUATION.md)
- [Threat model](docs/THREAT_MODEL.md)
- [Phase 0–4 completion audit](docs/COMPLETION_AUDIT.md)
- [Roadmap](ROADMAP.md)
- [Contributing](CONTRIBUTING.md)
- [Architecture decisions](docs/adr/README.md)

## Contributing and license

Issues and pull requests are welcome; start with [CONTRIBUTING.md](CONTRIBUTING.md). Report security
problems privately as described in [SECURITY.md](SECURITY.md).

ArchProof is licensed under the [Apache License 2.0](LICENSE).
