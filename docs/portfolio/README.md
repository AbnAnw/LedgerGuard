# LedgerGuard portfolio

LedgerGuard turns synthetic payment data into traceable reconciliation outcomes,
fraud alerts, and investigations. A reviewer can run the local demo, inspect
the records behind a decision, and verify the claims below against the repo.

[Demo script](DEMO.md) · [System diagrams](DIAGRAMS.md) · [Project README](../../README.md)

## Engineering evidence

| Area | Design and trade-off | Evidence |
| --- | --- | --- |
| Financial integrity | Decimal-safe amounts and UTC timestamps preserve precision and ordering. Source identity, payload fingerprints, and database constraints make retries safe. | [Domain model](../architecture/DATA_MODEL.md) · [Idempotency](../api/IDEMPOTENCY_AND_DATA_QUALITY.md) |
| Background work | PostgreSQL owns durable job state and Redis carries deliveries. This keeps API requests short and requires explicit recovery when publishing or execution fails. | [Background processing](../architecture/BACKGROUND_PROCESSING.md) |
| Security | Server-side role checks, bounded uploads, Redis rate limits, restricted database privileges, and append-only audit history reduce risk. Production identity, network controls, and retention need environment-specific verification. | [Threat model](../security/SECURITY_AND_PRIVACY.md) · [Audit design](../architecture/AUDIT_LOGGING.md) |
| Explainability | Deterministic rules retain inputs and rule versions. Explanations cite stored fields and abstain on insufficient evidence. The optional provider can order supported statements. Rule scores are triage signals. | [Fraud rules](../architecture/FRAUD_RULE_ENGINE.md) · [Alert explanations](../architecture/ALERT_EXPLANATIONS.md) |
| Observability | Request and job correlation helps connect structured logs, traces, and worker outcomes. Prometheus and Grafana show service health, queue depth, latency, and errors. | [Signals and failure drill](../architecture/OBSERVABILITY.md) |
| Testing | Unit tests check decisions and authorization. Component and browser tests check role workflows. Live PostgreSQL, Redis, and Celery tests catch integration and recovery failures. Production-image smoke checks validate packaging separately. | [Test strategy](../architecture/TEST_STRATEGY.md) · [Passing baseline CI](https://github.com/AbnAnw/LedgerGuard/actions/runs/47624392132) |

## Measured results

- **Reconciliation:** 13.51× throughput in the documented local comparison of
  an exhaustive baseline with indexed candidate selection. Both versions produced
  8,000 exact matches and 2,000 missing settlements for 10,000 synthetic transactions.
  The baseline used one sample and the indexed version used five measured samples.
  [Benchmark conditions and limitations](../operations/PERFORMANCE_AND_RESILIENCE.md)
- **Recovery:** Twenty idempotent submissions of a 10,000-row batch resolved to
  one durable job. After restarting the worker, PostgreSQL confirmed 10,000
  accepted records and zero rejections, duplicates, or conflicts. This was one
  local worker job. [Live drill](../operations/PERFORMANCE_AND_RESILIENCE.md)
- **Day 19 baseline:** 216 backend tests at 76% statement coverage, 23 frontend
  tests, 11 live integration tests, and three browser role journeys passed,
  together with the production-image smoke check. [Progress record](../../PROGRESS.md)

The measurements describe a local synthetic workload. The Cloud Run plan is
documented and production images were verified in Docker. Hosted deployment and
staging validation are pending. Settlements are supplied by the synthetic seeder.
[Deployment runbook](../operations/DEPLOYMENT.md) · [Known issues](../../PROGRESS.md#known-issues)

## Résumé bullets

- Improved reconciliation decision throughput **13.51×** on a local benchmark of
  10,000 synthetic transactions by indexing settlement candidates by reference
  and currency, preserving all expected match outcomes.
- Verified retry-safe ingestion using PostgreSQL and Celery: **20 submissions**
  of a 10,000-row synthetic batch returned one durable job, which completed after
  a worker restart with **10,000 accepted records and zero duplicates**.
