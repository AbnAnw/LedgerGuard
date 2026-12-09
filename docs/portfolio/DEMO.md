# LedgerGuard demo · 2 minutes 40 seconds

## Set up before recording

Use a fresh local stack and the three seed commands in the
[README](../../README.md#run-the-demo). Use the listed synthetic analyst and
auditor accounts. Keep the login screen, environment files, browser storage,
and developer tools out of the recording. Run reconciliation once as a
fallback so saved evidence is available if the recording budget is tight.
Leave at least one fraud alert unclaimed for the case segment.

| Time | On screen | Narration |
| --- | --- | --- |
| 0:00–0:20 | Open the analyst dashboard and show the [fixture catalog](../../sample-data/README.md). | “LedgerGuard helps payment operations teams trace discrepancies. The synthetic CSV and JSON samples include valid, rejected, duplicate, and conflicting rows. Validation records the reason for each outcome.” |
| 0:20–0:55 | Run reconciliation, use **Refresh status** as needed, then select **Review** on a discrepancy. | “The API queues a durable job. Redis delivers the job ID, and PostgreSQL stores its state and the result. Here I can see the financial inputs and the reason the settlement did or didn’t match.” |
| 0:55–1:25 | In Fraud alerts, select **Evaluate synthetic account**, **Explain alert**, and **Source fields**. | “This rule produced an alert with a stored version and input snapshot. The explanation cites those exact fields and preserves the decimal values. It can abstain if evidence is missing. The score is a triage signal.” |
| 1:25–1:55 | Reload the workspace after evaluation if the case tray has not refreshed. Use **Create case for …**, **Assign to me**, and add a synthetic note. | “An investigation starts from an identifiable alert. The case preserves ownership, notes, and transition history alongside that alert.” |
| 1:55–2:20 | Switch to the auditor and show **Audit history** and Reports. | “Auditors can inspect evidence and reports through a read-only workflow. Writes are enforced by the API, and audit history is append-only.” |
| 2:20–2:40 | Show the Grafana dashboard and benchmark summary. | “The local dashboard exposes latency, errors, and queued work. In the documented synthetic benchmark, indexing by reference and currency improved reconciliation throughput 13.51 times while preserving the expected outcomes.” |

The walkthrough uses the seeded reconciliation and fraud scenarios. They are
separate fixtures. The fixture catalog illustrates ingestion outcomes without
requiring a live upload in the recording.

## Verified interface captures

The screenshots use synthetic data from a fresh local Docker stack.
To recapture on a disposable, freshly seeded localhost stack, run from
`frontend/` after installing Playwright Chromium:

```powershell
$env:LEDGERGUARD_PORTFOLIO_CAPTURE = '1'
try { npm run test:e2e -- portfolio.spec.ts }
finally { Remove-Item Env:LEDGERGUARD_PORTFOLIO_CAPTURE }
```

The walkthrough writes a synthetic case and note to that test database.

![Analyst reconciliation workspace with run controls and summary metrics](images/reconciliation.png)

![Fraud alert explanation with an exact cited transaction field](images/alert-explanation.png)

![Auditor view of the investigation with its synthetic note and without write controls](images/auditor-case.png)
