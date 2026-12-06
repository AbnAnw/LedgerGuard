# LedgerGuard deployment runbook

Day 19 prepares a synthetic-only staging deployment. The release gate is a
local production-image smoke test covering image builds, the API listener,
static assets, migration packaging, and dependency failure behavior. Hosted
acceptance additionally requires private network connectivity, live migrations,
authenticated access, a worker round-trip, and a rehearsed rollback.

## Topology

Use an HTTPS application load balancer with IAP and one browser origin.
Route `/api/*` and `/health/*` to the API Cloud Run service and everything
else to the frontend Cloud Run service. Preserve the public host, allow it
explicitly in the API, and disable direct public access to service URLs.
IAP handles perimeter access; LedgerGuard still enforces its own roles.
Keep `/metrics` off the browser-facing URL map and expose it only through
an authenticated private monitoring path.

Run Celery in a Cloud Run worker pool with at least one manually provisioned
instance and explicit concurrency. Use a single-task Cloud Run job for
Alembic and role provisioning. All three backend workloads connect over the
same private VPC to Cloud SQL for PostgreSQL and a non-cluster Redis endpoint
with TLS and authentication. The queue is a transport. PostgreSQL is the
durable source of job and financial state.

Reference: [Cloud Run container contract](https://cloud.google.com/run/docs/container-contract),
[worker pools](https://cloud.google.com/run/docs/configuring/workerpools),
[Cloud SQL connectivity](https://cloud.google.com/sql/docs/postgres/connect-run),
[Redis TLS](https://cloud.google.com/memorystore/docs/redis/about-in-transit-encryption).

## Build and verify

From a clean checkout with Docker and Bash available:

```sh
bash infra/cloud-run/smoke.sh
```

The script creates a private disposable PostgreSQL instance, runs the
migration image twice, verifies the schema revision and audit grants, checks
the API on a non-default `PORT`, and exercises production Redis failure
behavior. It also verifies Nginx static assets and the worker entry point.
The normal Compose integration suite separately tests actual Redis delivery.
The smoke script runs in CI.

Publish the same three targets to an approved Artifact Registry using an
immutable Git SHA tag. Record the resulting digest for each image and deploy
by digest. Cloud Run expects Linux amd64 images (or a manifest that includes
amd64).

| Workload | Build context / target | Runtime |
| --- | --- | --- |
| API | `backend / production` | Image default, Cloud Run container port 8080 |
| Frontend | `frontend / production` | Image default, container port 8080 |
| Worker | Same API digest | `celery -A ledgerguard.worker.celery_app worker --loglevel=INFO --concurrency=2` |
| Migration | `backend / migration` | Image default, one task, retries disabled |

Example build for the API, using an already provisioned registry:

```sh
docker buildx build --platform linux/amd64 --target production \
  --tag "$REGISTRY/ledgerguard-api:$GIT_SHA" --push backend
```

Repeat with the frontend and migration targets and unique image names.
Pin the API and worker to the same build. Configure the frontend and API
services for internal and load-balancer ingress and disable their default
URLs where supported. Configure an HTTP startup probe for the API on
`/health/live` with the configured public Host header, or use a TCP startup
probe and verify HTTP through the load balancer. Use `/healthz` for the
frontend probe. Use `/health/ready` for release verification.

## Required configuration

Start with the non-secret [runtime settings example](../../infra/cloud-run/runtime.example.yaml)
for the API and worker. Replace the example host and origin in the environment
file supplied to Cloud Run.

- Create distinct service accounts for API, frontend, worker, and migration.
  Grant Secret Manager access per secret and pin referenced secret versions.
  The frontend requires no backend secret. Keep the owner database URL and
  runtime-role provisioning password exclusive to the migration identity.
- The API and worker use `APP_ENV=production`, `RATE_LIMIT_ENABLED=true`,
  `SYNTHETIC_DATA_ONLY=true`, explicit JSON `ALLOWED_HOSTS` and
  `CORS_ORIGINS` containing the HTTPS frontend origin. Inject the non-owner
  `DATABASE_URL`, `AUTH_SECRET_KEY`, and a non-default
  `DEMO_USER_PASSWORD` value to satisfy the production settings contract.
  The production API refuses the local demo password and demo seeding.
- For Cloud SQL provision a dedicated database, a migration owner with role
  provisioning rights, and a separate runtime login managed by the migration
  job. Use a private address and encrypted verified PostgreSQL connections
  (for example `sslmode=verify-full`, a matching verified DNS name and
  `sslrootcert` mounted from the approved CA source). Set a short connection
  timeout. Percent-encode URL credentials. Test the selected managed role
  privileges before moving traffic.
- Set `REDIS_URL`, `CELERY_BROKER_URL`, and `CELERY_RESULT_BACKEND` from
  Secret Manager. Use authenticated `rediss://` endpoints and the provider's
  TLS port, with verified server certificates and the CA available in the
  containers. Include `ssl_cert_reqs=required` in Celery Redis URLs.
  Broker and result examples use DB 0 and DB 1, respectively. Confirm the
  selected tier supports both databases, command set and client TLS options.
- Before a signed-in cloud demo, arrange approved user bootstrap with
  non-demo credentials and a compatible schema. A fresh deployment has no
  demo users, and the synthetic dataset seed commands are blocked in
  production. Keep this gate explicit until a hosted test identity and data
  provisioning path have been verified.

## Release sequence and rollback

1. Record the current service revisions, worker digest, migration revision,
   pinned secret versions and last verified restore point. Enable Cloud SQL
   automated backups and point-in-time recovery. Rehearse restore into an
   isolated instance before launch.
2. Configure VPC access and mount required CAs. Deploy the migration job with
   the owner `DATABASE_URL`, `DATABASE_RUNTIME_USER` and
   `DATABASE_RUNTIME_PASSWORD` only. Run it once per release and wait for
   success with `gcloud run jobs execute JOB --region REGION --wait`.
   Check the live Alembic head and restricted audit grants.
3. Deploy candidate API and frontend revisions without shifting user traffic.
   Use an authorized staging route to test liveness, readiness, TLS, denied
   unauthenticated access, and an authorized role workflow. Verify the
   frontend requests the same HTTPS origin. Stage the candidate worker with
   a separate synthetic queue environment and verify a broker round-trip.
4. Quiesce new job submission and drain or reconcile in-flight work before
   replacing the worker, especially for incompatible payload changes. Cloud
   Run shutdown can interrupt long tasks. Verify redelivery behavior, queue
   lag and stuck durable jobs on the chosen worker runtime. Shift service
   traffic gradually and re-enable submissions after worker health is verified.
5. Monitor request failures, job failures, oldest queue item, duplicate
   deliveries, DB connection pressure and readiness. Use Cloud Logging
   correlation IDs, a private metrics collector, and an authenticated HTTPS
   OTLP endpoint if enabled. Check the trace path from API to worker.
6. If health or correctness degrades, pause submissions, restore traffic to
   the prior API and frontend revisions and redeploy the previous compatible
   worker digest. Roll back app traffic independently of migrations only
   when the schema remains compatible. For an incompatible change, use the
   approved forward repair or restore procedure and reconcile jobs against
   PostgreSQL. Avoid automatic database downgrades.

See [Cloud Run traffic and rollback](https://cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration)
and [Cloud Run secrets](https://cloud.google.com/run/docs/configuring/services/secrets).

### Hosted smoke checklist

From an authorized staging browser, open the home page, load
`/health/live` and `/health/ready`, and expect HTTP 200 with both
dependencies up. In the same IAP session, call a protected endpoint such as
`/api/v1/fraud/alerts` before signing into LedgerGuard and expect 401.
Confirm `/metrics` through the public host returns 404. Sign in with an
approved test analyst, queue one synthetic reconciliation, and verify that
it reaches a terminal success with one persisted result set after replay.
Check the matching job correlation ID in API and worker logs. Sign in as
the auditor and verify the same evidence is readable and that a write is
denied. Record results alongside image digests, revision IDs and migration
head.

## Hosting gates

Hosted execution requires an authorized GCP project and billing, a region
with worker-pool support, artifact and service identities, a private VPC,
Cloud SQL and Redis access, a verified DNS/TLS/IAP route, and approved cloud
test users. Confirm connection budgets, worker shutdown behavior, ingress
policies, TLS trust, and backup recovery in that environment.
