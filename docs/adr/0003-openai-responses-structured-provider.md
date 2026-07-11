# ADR 0003: Implement one OpenAI Responses Structured Outputs Provider

- Status: Accepted
- Date: 2026-07-11

## Context

The MVP needs one complete model Provider for decision extraction and semantic conflict assessment,
while preserving project-owned orchestration, evidence gates, budgets, and replay semantics.

## Decision

Implement a narrow OpenAI adapter over HTTPS:

- Responses API for extraction and assessment;
- Pydantic-derived strict JSON schemas;
- fixed instructions separated from JSON-serialized untrusted source/code;
- no tools, no credentials, no previous-response state, and store=false;
- explicit refusal/incomplete/malformed/HTTP failure handling;
- optional Embeddings API with text-embedding-3-small and 1024 configured dimensions;
- configurable model alias, currently defaulting to gpt-5.6;
- current input/output prices supplied by the operator, never frozen as a stale source-code table.

The deterministic demo Provider remains the default for tests and the ten-minute local demo. It is
clearly labeled as one-rule test behavior, not a general model.

Official sources checked for this decision:

- [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create)
- [Embeddings](https://developers.openai.com/api/reference/resources/embeddings/methods/create)
- [Current model guidance](https://developers.openai.com/api/docs/guides/latest-model)

## Consequences

- Provider payloads are type-checked and vendor behavior is isolated from domain code.
- Tests can replace HTTP with a MockTransport and incur no network/cost.
- The application—not the Provider—owns tools, transitions, publication, and evidence validation.
- Direct HTTPS means ArchProof must maintain response parsing and API-version compatibility.
- Real-model quality and pricing still require a representative evaluation before defaults can be
  described as optimal.

## Revisit when

- a second Provider is implemented and exposes a useful common abstraction gap;
- official API semantics change;
- evaluations show a different model or embedding dimension materially improves the quality/cost
  frontier;
- a vendor SDK provides measurable safety/maintenance value without taking over orchestration.
