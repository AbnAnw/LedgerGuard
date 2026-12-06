# Evidence-grounded alert explanations

The Fraud monitor can request an explanation for one stored alert. The API
requires both alert and reconciliation read permissions and audits successful
reads. It returns fixed statements with record IDs, exact field paths, and
stored values. Decimal strings are preserved.

Use the immutable fraud snapshot. Require a known evidence schema, matching
subject and rule version, and a stored triggered decision with a metric and
threshold. Abstain when those fields cannot support the explanation. Include
optional reconciliation context from the alert's explicit result, or from the
latest completed run linked to the same transaction with a cutoff at or before
the fraud evaluation cutoff. Report missing context or tied cutoffs separately.
Reconciliation context contributes no claim about the cause of the fraud alert.

An optional provider receives allowlisted citations and proposes a statement
order by ID. Application code owns every sentence and citation. Unknown,
duplicate, or missing IDs and provider exceptions trigger deterministic fallback.
The default uses that fallback directly. A future remote adapter should provide
a timeout and data-transfer controls. No live model credential is needed.

After seeding fraud fixtures, sign in as the synthetic analyst, select
**Evaluate synthetic account** and then **Explain alert** on a result. Expand
**Source fields** to inspect the cited record IDs and values. The equivalent
request is `GET /api/v1/fraud/alerts/{alert_id}/explanation`. An authorized
request for an unknown alert returns 404. Supported and abstained responses
both return 200 with an explicit `status`.

Acceptance covers answerable, ambiguous, missing, and unsupported evidence,
provider errors and invalid output, API permissions, and analyst-facing UI
loading, successful explanations, and abstention. No schema change is needed.
