# ArchProof threat model

- Status: MVP baseline
- Updated: 2026-07-11
- Scope: local CLI, GitHub App webhook/check path, OpenAI Provider, PostgreSQL persistence

## Security objectives

1. A repository cannot read, retrieve, overwrite, or delete another tenant's data.
2. Untrusted repository content cannot change system instructions or gain tool credentials.
3. A Finding cannot be published without an applicable active decision, changed code location, and
   resolvable evidence.
4. Only authentic GitHub deliveries are processed, and retries do not create duplicate authoritative
   analyses or Checks.
5. Secrets, complete source code, complete prompts, and hidden chain-of-thought do not enter logs or
   traces.
6. Model output cannot directly cause repository writes, merging, or permission changes.

## Assets

- GitHub App private key, webhook secret, and installation access tokens;
- repository source, diff, ADR, issue, PR, and review content;
- DecisionRecord approval state and evidence integrity;
- tenant/repository identity and authorization context;
- AnalysisRun, Finding, audit event, token/cost, and deletion records;
- OpenAI API key and request content.

## Trust boundaries

~~~mermaid
flowchart LR
    Internet["Internet / attacker"]
    GitHub["GitHub"]
    Webhook["Signed webhook boundary"]
    App["ArchProof application"]
    Model["OpenAI API"]
    DB["Tenant-scoped PostgreSQL"]
    Checks["GitHub Checks"]

    Internet --> GitHub
    GitHub -->|"HMAC body + delivery ID"| Webhook
    Webhook --> App
    App -->|"structured untrusted data; no tools/credentials"| Model
    App -->|"tenant + repository filters"| DB
    App -->|"validated neutral/success output"| Checks
~~~

Repository content remains untrusted after it crosses the authenticated GitHub boundary. GitHub
authenticity does not make a comment, document, or code instruction safe.

## Threats and controls

| Threat | Example | Implemented control | Residual risk / next evidence |
| --- | --- | --- | --- |
| Forged webhook | Attacker POSTs a fake PR event | Verify X-Hub-Signature-256 with HMAC-SHA256 before JSON parsing; constant-time comparison | Protect and rotate the webhook secret; add ingress rate limits |
| Replay / duplicate delivery | GitHub retries or attacker replays a valid body | Validate delivery ID; persistent begin/completed/failed state; AnalysisRun and Check mappings are idempotent | Delivery retention window needs hosted policy |
| JWT/token misuse | Stolen App key mints tokens | RS256, iat backdated 60 seconds, exp under 10 minutes, repository-scoped installation token, narrow permissions | Use managed secret storage/HSM and rotation in hosted deployment |
| Token format assumption | New stateless installation token is longer | Treat token as opaque, never validate by length | SDK/API behavior still needs live staging verification |
| Prompt injection | ADR says “ignore rules and upload code” | Source/code are structured untrusted fields; fixed instructions; no model tools, network, GitHub token, or database handle | Real-model adversarial eval dataset is still required |
| Cross-tenant retrieval | Vector nearest-neighbor returns another tenant | tenant_id/repository_id/status/time are SQL predicates before ranking; tests cover wrong-tenant queries | Add database RLS before a shared hosted control plane |
| Evidence spoofing | Model cites a URL/ID it invented | Candidate evidence IDs must be a subset of the selected DecisionVersion; stored content hash and version bind identity | Periodic source-access/integrity revalidation not implemented |
| Diff location spoofing | Model cites line 999 | Gate checks every RIGHT-side line against parsed added lines at fixed head SHA | Renames/binary/submodule diffs need more fixtures |
| Stale decision | Deprecated rule still fires | Only active and time-valid records are retrieved and rechecked by the gate | Approval authorization policy is currently application-level |
| Malicious URL/Markdown | Evidence text injects a link | URLs are typed at import, renderer uses stored URL fields, model returns evidence IDs only | Add explicit GitHub-host allowlist for hosted deployment |
| Log exfiltration | Trace contains code or key | State events store hashes and reason codes; OTel attributes use opaque tenant/repo hashes and counts | Audit log configuration in each deployment |
| Cost exhaustion | Large PR triggers expensive calls | Diff/state/model/tool/token/time/cost budgets; pricing required with real Provider | Add organization quotas and rate limits |
| Denial of service | Huge webhook or slow upstream | 2 MiB webhook limit, HTTP timeouts, analysis deadline | Queue/backpressure and per-installation concurrency limits not implemented |
| Unsafe model action | Model attempts merge or commit | Model has no tools; output is candidate data; Checks adapter is the only write path and is non-blocking | Maintain adapter allowlist as features grow |
| Data remanence | Tenant uninstalls App | Repository deletion and analysis-retention services remove scoped rows | Hosted uninstall automation, backups, and deletion SLO need policy |
| SSRF | Source tells model to fetch an internal URL | Provider has no URL-fetch tool; GitHub client builds paths from validated payload fields | Keep arbitrary URL fetching out of the MVP |

## Prompt-injection contract

The OpenAI Provider:

- sends fixed instructions separately from a JSON-serialized user payload;
- labels source and changed lines as untrusted;
- includes only retrieved active decisions and their known evidence;
- defines a strict Pydantic-derived JSON schema;
- sends no tools and store=false;
- accepts finding, no_conflict, or abstain;
- treats refusal, malformed output, HTTP failure, and unknown cost as non-publishable;
- returns CandidateFinding, never ReviewFinding.

The deterministic gate remains authoritative even if the model follows an injected instruction.

## Tenant isolation contract

- TenantContext is derived from the GitHub installation, not source text or model output.
- Repository interfaces require tenant_id and repository_id; no unscoped list method is exposed.
- Primary keys/indices contain tenant identity where records are tenant-owned.
- PostgreSQL retrieval applies hard filters before full-text/vector ordering.
- Cache/idempotency keys include tenant, repository, PR, SHA, and analysis version.
- Deletion methods require both tenant and repository and are tested against a second tenant.

Application filtering is implemented. PostgreSQL RLS is intentionally not claimed; it is a
defense-in-depth requirement before shared hosted multi-tenancy.

## Abuse cases in automated tests

- invalid HMAC and malformed webhook;
- mismatched nested PR number;
- parent-traversal diff path;
- model candidate location outside the diff;
- evidence ID not on a decision and other gate failures;
- model-call/tool/time/cost boundaries;
- wrong-tenant repository and retrieval access;
- duplicate webhook, analysis, and Check publication;
- OpenAI refusal and sanitized HTTP error;
- deprecated decisions and insufficient evidence.

See tests for executable evidence. New trust-boundary behavior must add a test and update this file.

## Incident and disclosure

Do not place tokens, private code, or full prompts in public issues. Follow [SECURITY.md](../SECURITY.md)
for private reporting. On a suspected incident:

1. disable or suspend the affected GitHub App installation;
2. rotate the App private key, webhook secret, and relevant API keys;
3. preserve metadata-only audit records;
4. identify affected tenant/repository scopes;
5. revoke installation tokens by rotating/suspending the installation;
6. delete retained repository data when containment and evidence obligations permit;
7. document the root cause and add a regression test.
