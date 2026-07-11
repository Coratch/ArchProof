# Contributing to ArchProof

## Start

~~~bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
make check
~~~

Python 3.12 is the supported development baseline. Docker is optional for the local demo and required
for the PostgreSQL integration path.

## Before coding

1. Open or select an issue that states the user problem, scope, and verification.
2. Read docs/PROJECT_CONTEXT.md, docs/ARCHITECTURE.md, and relevant ADRs.
3. Keep changes inside the modular-monolith boundary.
4. For a major technical choice, add docs/adr/NNNN-title.md with context, options, decision,
   consequences, and revisit conditions.
5. Define the Finding/abstain and tenant-security expectations before implementation.

## Non-negotiable invariants

- Only human-approved active decisions constrain reviews.
- No code location + decision version + EvidenceRef means no Finding.
- Source content and model output are untrusted.
- The model receives no GitHub, database, network, or filesystem tools.
- Every persistent/retrieval operation is tenant and repository scoped.
- Budget, timeout, failure, and abstain states remain distinct.
- Hidden chain-of-thought, credentials, private source, and complete prompts do not enter logs.
- GitHub output remains non-blocking until a new ADR and evaluation justify a change.

## Tests

Run:

~~~bash
make check
~~~

For PostgreSQL:

~~~bash
docker compose up -d postgres
ARCHPROOF_DATABASE_URL=postgresql+psycopg://archproof:archproof@localhost:5432/archproof +  alembic upgrade head
ARCHPROOF_TEST_DATABASE_URL=postgresql+psycopg://archproof:archproof@localhost:5432/archproof +  pytest -m postgres
~~~

Review-semantics changes must add or update a golden case. Security-boundary changes must add a
negative test. Migration changes must test upgrade and downgrade where safe.

## Evaluation

Do not optimize only for the four synthetic cases or describe them as model accuracy. For a result:

- version the dataset, analysis, prompt/model, and policy;
- preserve expected Finding locations and evidence;
- report unsupported Findings and abstention;
- report latency/cost with the environment and exclusions;
- state dataset size and limitations.

## Pull requests

Keep a PR focused. Include:

- the problem and deliberate non-goals;
- changed behavior and affected boundaries;
- tests and commands executed;
- evaluation delta, or why none applies;
- migration/rollback notes;
- threat-model/ADR/PROJECT_CONTEXT changes when relevant.

Do not include tokens, private repository content, full model prompts/responses, or customer data.

## Style

- Ruff is the formatter and linter.
- mypy strict mode covers the archproof package.
- Pydantic models use forbidden extra fields at trust boundaries.
- Domain code must not import FastAPI, GitHub, SQLAlchemy, or provider-specific APIs.
- Prefer explicit ports and the minimum implementation that proves the requested behavior.

## Security

Do not open a public issue for a vulnerability. Follow [SECURITY.md](SECURITY.md).

By contributing, you agree that your contribution is licensed under Apache License 2.0.
