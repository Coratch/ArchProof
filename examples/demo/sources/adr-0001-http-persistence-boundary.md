# ADR 0001: Keep HTTP handlers outside persistence

Status: Accepted
Decision: HTTP handlers must not import persistence modules directly.
Rationale: Application services own transaction boundaries and keep transport code independent from storage.
Scope: src/payments/**
Keywords: HTTP, handler, persistence, application service, transaction
Confidence: 0.98

The payments HTTP adapter calls an application service. Only the application service may depend on
the persistence port. This lets tests replace storage and prevents transaction policy from leaking
into transport code.
