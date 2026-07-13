# Security policy

## Supported versions

ArchProof is pre-1.0. Security fixes target the latest master branch and latest tagged 0.x release when
one exists. No older-version support window is promised yet.

## Report privately

Use the repository's
[private security advisory form](https://github.com/Coratch/ArchProof/security/advisories/new).

Do not open a public issue. Do not include live GitHub App private keys, webhook secrets, installation
tokens, API keys, private repository source, customer evidence, full prompts, or exploit data beyond
what is required to reproduce safely.

Include:

- affected commit/version and component;
- security impact and required preconditions;
- minimal sanitized reproduction;
- whether you observed cross-tenant access, unsupported Findings, credential exposure, or writes;
- suggested mitigation if known.

## Response

Maintainers will acknowledge through the private advisory, validate impact, coordinate a fix and
release, and credit reporters who want attribution. This project does not publish response-time or
embargo SLAs before a staffed maintenance process exists.

## Scope priorities

High-priority areas include:

- webhook authentication/replay;
- GitHub App JWT, installation tokens, or excess permission;
- cross-tenant storage/retrieval/deletion;
- prompt injection that crosses the deterministic evidence gate;
- fabricated or tampered EvidenceRef publication;
- secret/private-code leakage in logs, traces, Provider payloads, or Checks;
- model output causing an unauthorized external write;
- budget bypass or denial-of-service with material impact.

The current boundaries and residual risks are documented in
[docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).
