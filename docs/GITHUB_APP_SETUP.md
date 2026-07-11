# GitHub App setup

This guide configures the MVP's read-only PR analysis and non-blocking Check path. It does not grant
ArchProof permission to modify repository contents, merge pull requests, or manage issues.

## Required repository permissions

| Permission | Level | Used for |
| --- | --- | --- |
| Pull requests | Read | Fetch the fixed PR diff |
| Checks | Read and write | Create the ArchProof Check run |
| Metadata | Read | GitHub-required baseline metadata |

Do not enable Contents, Administration, Workflows, Members, Deployments, or Secrets for the current
MVP. If a future GitHub-native evidence importer needs Contents or Issues, add that permission only
with implementation, tests, threat-model changes, and a new review of least privilege.

Subscribe only to the pull_request event. The worker handles opened, reopened, synchronize, and
ready_for_review; other actions and draft PRs are ignored.

## Registration

1. In GitHub, create a new GitHub App.
2. Set the webhook URL to the public HTTPS endpoint ending in /webhooks/github.
3. Set Content type to application/json.
4. Generate a high-entropy webhook secret and store it in a secret manager.
5. Apply the permissions and event above.
6. Disable user authorization/OAuth features; this server-to-server flow does not use them.
7. Generate a private key and mount the PEM read-only into the API and worker containers.
8. Install the App only on repositories intended for ArchProof analysis.

GitHub's current documentation requires an RS256 App JWT with iat, exp no more than ten minutes in
the future, and iss. ArchProof uses the App client ID as iss, backdates iat by 60 seconds for clock
skew, and sets exp nine minutes ahead. It exchanges that JWT for a repository-scoped installation
token and treats the token as an opaque, variable-length secret.

References:

- [Generating a GitHub App JWT](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-json-web-token-jwt-for-a-github-app)
- [Generating an installation access token](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app)
- [Validating webhook deliveries](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries)
- [GitHub Checks API](https://docs.github.com/en/rest/checks/runs)

## Configuration

Copy .env.example and set:

~~~dotenv
ARCHPROOF_DATABASE_URL=postgresql+psycopg://archproof:archproof@localhost:5432/archproof
ARCHPROOF_WEBHOOK_SECRET=<secret>
ARCHPROOF_GITHUB_APP_CLIENT_ID=<client-id>
ARCHPROOF_GITHUB_PRIVATE_KEY_PATH=/absolute/or/mounted/path/app.pem
~~~

Never put the PEM, webhook secret, installation token, OpenAI key, or private source in Git.

The client sends X-GitHub-Api-Version: 2026-03-10. Review that version against current GitHub
documentation during upgrades; it is centralized in Settings.

## Database and processes

~~~bash
docker compose up -d postgres
make migrate
~~~

For the included evidence scenario, seed an active decision under the installation tenant:

~~~bash
archproof seed-demo-db \
  --tenant-id github-installation:<installation-id> \
  --repository-id owner/repository
~~~

Run both processes:

~~~bash
make api
archproof worker --poll-seconds 2
~~~

The API authenticates and validates the delivery, inserts one durable analysis_jobs row, and returns
queued. The worker leases the job, obtains a repository-scoped token, fetches the diff, executes the
bounded review, and publishes a Check. A crashed lease can be reclaimed; failures retry with bounded
backoff up to three attempts.

Docker Compose defines app and worker services sharing PostgreSQL.

## Check conclusions

| Analysis outcome | GitHub conclusion | Merge-blocking intent |
| --- | --- | --- |
| completed_without_findings | success | No |
| completed_with_findings | neutral | No |
| abstained | neutral | No |
| failed / timed_out / budget_exhausted | neutral | No |

ArchProof intentionally does not emit failure or action_required in the MVP. Repository administrators
should not configure this Check as a required blocking gate until a future ADR changes the product
boundary and the evaluation evidence supports it.

## Verification

Before exposing the webhook:

~~~bash
make check
ARCHPROOF_DATABASE_URL=<postgres-url> alembic upgrade head
ARCHPROOF_TEST_DATABASE_URL=<postgres-url> pytest -m postgres
~~~

The test suite covers HMAC failure, malformed payloads, RSA JWT claims, repository-scoped token
requests, opaque installation token format, PR diff Accept headers, neutral Checks, durable job
deduplication, lease/retry behavior, and Check idempotency.

The adapter is verified with controlled HTTP transports. A maintainer must also run a staging
installation before claiming live GitHub compatibility for a release.

## Rotation and uninstall

- Webhook secret: rotate in GitHub and deployment together; reject deliveries signed with the old
  value after the cutover.
- Private key: add a new GitHub App key, deploy it, then revoke the old key.
- Installation token: do not persist; cached tokens expire and are refreshed before expiry.
- Uninstall: stop new jobs, let or cancel in-flight work, and invoke tenant/repository deletion under
  the documented data-lifecycle policy.
