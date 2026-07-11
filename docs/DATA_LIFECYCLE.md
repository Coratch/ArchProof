# Data lifecycle

## Data classes

| Data | Purpose | Contains repository content? |
| --- | --- | --- |
| SourceSnapshot | Immutable evidence version | Yes |
| DecisionRecord payload | Approved statement, rationale, scope, excerpts | Yes, selected excerpts |
| AnalysisRun payload | Findings, evidence, state metadata | Selected excerpts through EvidenceRef |
| analysis_jobs payload | GitHub event metadata | No diff; repository/PR identifiers |
| webhook_deliveries | Replay/idempotency state | No |
| github_check_runs | Publication idempotency | No |
| traces/logs | Operation and evaluation | Must not |

## Implemented operations

DataLifecycleService.delete_repository requires tenant_id and repository_id. In one transaction it
deletes queued jobs, Check mappings for matching analyses, AnalysisRuns, DecisionRecords, and
SourceSnapshots. Tests retain a second tenant's record to prove the scope.

DataLifecycleService.purge_analyses_before deletes one tenant's AnalysisRuns before a cutoff and their
Check mappings. It does not delete DecisionRecords or evidence snapshots because active decisions may
still reference them.

## Policy defaults

This repository does not impose hosted retention values without product/legal context. A deployment
must define:

- SourceSnapshot and DecisionRecord retention while a repository is connected;
- AnalysisRun, job, delivery, trace, and backup retention;
- uninstall and explicit deletion SLO;
- export format and authorization;
- legal hold behavior;
- backup deletion propagation;
- whether Provider requests qualify for a zero-data-retention arrangement.

Until defined, do not market the repository as a compliant hosted service.

## Deletion workflow

1. Authenticate an operator or uninstall event and derive TenantContext outside user/model content.
2. Stop or reject new jobs for the repository.
3. Allow or cancel leased jobs according to policy.
4. Call delete_repository with the derived tenant and exact repository.
5. Delete external telemetry/content samples, if any.
6. Propagate to backups under the deployment retention schedule.
7. Record metadata-only completion evidence without restoring deleted source.

Database RLS and hosted uninstall automation remain future defense-in-depth work.
