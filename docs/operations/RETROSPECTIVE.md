# LedgerGuard v1.0.0 retrospective

LedgerGuard v1.0.0 is a local, synthetic-data portfolio release. Start with the
[demo](../../README.md#run-the-demo), then follow a reconciliation discrepancy
through its stored inputs, open a cited fraud alert, and review a case as an
auditor. See the [release verification](../../PROGRESS.md#day-21-verification)
for the clean-clone results.

## Lessons learned

- Keeping job state and decision evidence in PostgreSQL made Redis delivery
  and worker restarts recoverable. The recovery drill verified the final
  financial records as well as the job status.
- Measuring the matching workload isolated candidate selection as the main
  bottleneck. Comparing complete outcomes with the exhaustive implementation
  made the index change verifiable.
- Real-service and browser tests exposed failures beyond unit coverage,
  including broker compatibility and the shared rate-limit budget in browser
  CI. Both are now exercised in the assembled stack.

## Known limitations

- The settlement feed is a synthetic seed. A supported settlement-ingestion
  contract and validation pipeline are needed for external feeds.
- Rules and benchmarks use labeled synthetic scenarios. Detection accuracy,
  capacity, and availability under real workloads are unmeasured.
- Production images and migration permissions were exercised locally.
  Cloud Run networking, managed dependencies, backup restoration and identity
  controls need a hosted staging exercise. See the
  [deployment runbook](DEPLOYMENT.md).
- Demo authentication uses seeded local users. MFA and external identity
  provider integration are pending.

## Next three improvements

1. Add settlement CSV and JSON ingestion with source-scoped idempotency,
   persisted rejection evidence, and end-to-end reconciliation tests.
2. Integrate an identity provider with MFA, explicit role mapping, and tests
   for account deactivation and privilege changes.
3. With an authorized GCP staging project, rehearse migrations, worker
   recovery, backup restoration, and rollback. Record results and use a
   representative synthetic load to establish service targets.
