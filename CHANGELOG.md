# Changelog

All notable changes are documented here. The project follows semantic versioning after the first tag.

## Unreleased

### Added

- Product, architecture, project-context, and three architecture decision records.
- Versioned evidence, decision, finding, budget, state-event, and analysis domain models.
- Reproducible local demo with ADR and historical PR evidence.
- Human decision curation, bounded six-state orchestration, deterministic evidence gates, and
  JSON/Markdown renderers.
- Deterministic demo Provider and OpenAI Responses/Embeddings Provider.
- GitHub App signature/auth/client adapters, durable job dispatcher/worker, and non-blocking Checks.
- SQLAlchemy/Alembic persistence, PostgreSQL FTS/pgvector retrieval, tenant isolation, and deletion.
- OpenTelemetry metadata sink.
- Golden evaluation, generated demo GIF, tests, CI, templates, and open-source maintenance files.

### Known limitations

- The quality dataset is synthetic and does not measure real-model accuracy.
- Live GitHub/OpenAI staging and PostgreSQL load tests are not represented by the offline result.
- GitHub-native historical evidence ingestion and a human approval UI are not implemented.
- Hosted authorization, RLS, retention SLOs, backups, and concurrency controls remain future work.
