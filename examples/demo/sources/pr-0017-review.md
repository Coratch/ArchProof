# PR 17 review: Keep HTTP handlers outside persistence

Status: Merged
Decision: HTTP handlers must not import persistence modules directly.
Rationale: A prior production incident was caused by a handler bypassing the application transaction boundary.
Scope: src/payments/**
Keywords: HTTP, handler, persistence, application service, transaction
Confidence: 0.92

Review resolution: move the database call from src/payments/http.py to PaymentsService and retain
the HTTP module as a transport adapter.
