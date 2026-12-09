# LedgerGuard

**Trace a payment discrepancy from transaction to settlement, investigation, and audit.**

LedgerGuard is a transaction reconciliation and fraud-monitoring platform built with React, FastAPI, PostgreSQL, Redis, and Celery. The local demo uses synthetic data and gives administrators, operations analysts, and auditors distinct access to workflows and evidence.

[Run the demo](#run-the-demo) · [Engineering evidence](#engineering-evidence) · [Roadmap](PROJECT_PLAN.md) · [Retrospective](docs/operations/RETROSPECTIVE.md) · [CI](https://github.com/AbnAnw/LedgerGuard/actions/workflows/ci.yml)

[Portfolio package](docs/portfolio/README.md) · [2:40 demo and screenshots](docs/portfolio/DEMO.md) · [System diagrams](docs/portfolio/DIAGRAMS.md)

```mermaid
flowchart LR
    I["Synthetic CSV or JSON"] --> V["Validate and deduplicate"]
    V --> R["Reconcile against settlements"]
    V --> F["Evaluate fraud rules"]
    F --> C["Investigate alerts in cases"]
    R --> E["Reports and audit evidence"]
    C --> E
```

## Run the demo

From a local clone, with Docker and Docker Compose v2 running:

```sh
docker compose up -d --build --wait
docker compose exec -T api ledgerguard-seed
docker compose exec -T api ledgerguard-seed-reconciliation
docker compose exec -T api ledgerguard-seed-fraud
```

Open the [local app](http://localhost:5173). For an unchanged local Compose setup, the three accounts below use the demo password `DemoOnly!ChangeMe123456`. See the [setup guide](docs/operations/LOCAL_DEVELOPMENT.md) for overrides, ports, and troubleshooting.

| Demo account | What to try |
| --- | --- |
| `analyst@ledgerguard.invalid` | Queue reconciliation, evaluate fraud rules, and investigate alerts. |
| `auditor@ledgerguard.invalid` | Review evidence, reports, and audit history with read-only access. |
| `admin@ledgerguard.invalid` | Inspect administrative, operations, and audit workspaces. |

1. **Reconcile.** As the analyst, open the reconciliation workspace and run matching for the seeded account. Inspect the stored reason behind a discrepancy. The [demo fixture](sample-data/reconciliation-v1.json) defines the expected outcomes and matching window.
2. **Investigate.** In Fraud alerts, select **Evaluate synthetic account**, then **Explain alert** to inspect its cited evidence. Create a case from an unclaimed alert in the Cases workspace.
3. **Review.** Sign in as the auditor to reconstruct decisions in Audit history and inspect the reconciliation and case reports.

To try ingestion separately, submit the [JSON or CSV fixtures](sample-data/README.md) through the [local API docs](http://localhost:8000/docs) using the [ingestion contract](docs/api/TRANSACTION_INGESTION_V1.md). Stop the stack with `docker compose down` to keep the local data volumes.

## Engineering evidence

| Design | Where to inspect it |
| --- | --- |
| **Decimal-safe money and UTC timestamps** across API, storage, and display | [Money decision](docs/decisions/0001-decimal-money.md) · [Domain model](docs/architecture/DATA_MODEL.md) |
| **Retry-safe ingestion and durable background jobs** with PostgreSQL as the job record and Redis as transport | [Idempotency contract](docs/api/IDEMPOTENCY_AND_DATA_QUALITY.md) · [Worker design](docs/architecture/BACKGROUND_PROCESSING.md) |
| **Explainable reconciliation and fraud rules** with stored matching reasons, rule versions, and inputs | [Reconciliation contract](docs/api/RECONCILIATION_V1.md) · [Fraud rules](docs/architecture/FRAUD_RULE_ENGINE.md) |
| **Grounded analyst explanations** with exact citations, deterministic fallback, and explicit abstention | [Explanation contract](docs/architecture/ALERT_EXPLANATIONS.md) |
| **Role boundaries and traceable investigations** with API-enforced permissions and append-only audit history | [Security review](docs/security/SECURITY_AND_PRIVACY.md) · [Case workflow](docs/architecture/CASE_MANAGEMENT.md) · [Audit design](docs/architecture/AUDIT_LOGGING.md) |
| **Operational visibility** through correlated logs, OpenTelemetry traces, Prometheus metrics, and Grafana | [Observability design](docs/architecture/OBSERVABILITY.md) · [Architecture overview](docs/architecture/OVERVIEW.md) |

The [Day 17 benchmark](docs/operations/PERFORMANCE_AND_RESILIENCE.md) measured **13.51× reconciliation throughput** after indexing settlement candidates on a local workload of 10,000 synthetic transactions and 8,000 settlements. Both versions returned 8,000 exact matches and 2,000 missing settlements. The runbook records the environment, sample counts, and limits of the comparison.

## Verify and explore

The [maintenance baseline](https://github.com/AbnAnw/LedgerGuard/actions/runs/47619567742) passed the backend, frontend, security, and integration/browser CI jobs. The [progress log](PROGRESS.md) records local results, including 201 backend tests, 11 live integration tests, 21 frontend tests, and three browser role journeys. Reproduce the checks with the [local development guide](docs/operations/LOCAL_DEVELOPMENT.md) and [test strategy](docs/architecture/TEST_STRATEGY.md).

- [Product specification](docs/PRODUCT_SPEC.md) and [entity relationships](docs/architecture/ERD.md)
- [Analyst dashboard](docs/ui/ANALYST_DASHBOARD.md) and [reporting and CSV exports](docs/architecture/REPORTING_AND_EXPORT.md)
- [Roadmap and completion criteria](PROJECT_PLAN.md) and [known issues](PROGRESS.md#known-issues)

**Scope.** The verified baseline runs locally with synthetic data. Settlements are supplied by the demo seeder, and alert explanations use the deterministic renderer. The [deployment runbook](docs/operations/DEPLOYMENT.md) covers production images, migrations, smoke checks, and the proposed Cloud Run setup. Hosted verification requires an authorized GCP environment. No open-source licence has been selected.
