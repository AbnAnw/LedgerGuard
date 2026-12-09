# LedgerGuard system diagrams

## Local architecture

```mermaid
flowchart LR
  User["Administrator · analyst · auditor"] --> UI["React / TypeScript"]
  UI --> API["FastAPI · role checks and workflows"]
  API --> DB[("PostgreSQL · facts, jobs, audit")]
  API --> Redis[("Redis · broker and rate limits")]
  Redis --> Worker["Celery worker"]
  Worker --> DB
  Prom["Prometheus"] -->|scrapes| API
  Grafana["Grafana"] -->|queries| Prom
```

## Sequence · queued reconciliation

```mermaid
sequenceDiagram
  actor Analyst
  participant API as FastAPI
  participant DB as PostgreSQL
  participant Broker as Redis
  participant Worker as Celery
  Analyst->>API: Submit run with idempotency key
  API->>DB: Persist or replay durable job
  API->>Broker: Publish eligible job ID
  API-->>Analyst: Return job state
  Broker->>Worker: Deliver job ID
  Worker->>DB: Read facts and persist results and job state
  Analyst->>API: Poll job and read reconciliation evidence
  API->>DB: Read durable state and saved results
  API-->>Analyst: Return outcome and evidence
```

## Data flow · records to evidence

```mermaid
flowchart TD
  Upload["Synthetic CSV / JSON"] --> Validation["Schema and identity validation"]
  Validation --> Batch["Batch and row evidence"]
  Validation --> Facts["Accepted transactions"]
  Seed["Synthetic settlement seed"] --> Matching["Reconciliation decisions"]
  Facts --> Matching
  Facts --> Rules["Versioned fraud rules"]
  Rules --> Alerts["Alerts and evidence"]
  Matching --> Explanation["Cited explanation when eligible"]
  Alerts --> Explanation
  Alerts --> Cases["Cases, notes and transitions"]
  Matching --> Reports["Reports and CSV exports"]
  Cases --> Reports
  Batch --> Audit["Append-only audit history"]
  Matching --> Audit
  Cases --> Audit
```

## Proposed hosting · Cloud Run staging

```mermaid
flowchart LR
  Browser["Approved browser"] --> Edge["HTTPS load balancer and IAP"]
  Edge -->|assets and pages| Web["Cloud Run frontend"]
  Edge -->|API and health routes| API["Cloud Run API"]
  subgraph Private["Private dependency connectivity"]
    SQL[("Cloud SQL PostgreSQL")]
    Queue[("TLS Redis")]
  end
  API --> SQL
  API --> Queue
  Worker["Cloud Run worker pool"] --> Queue
  Worker --> SQL
  Job["Single-task migration job"] --> SQL
  Secrets["Secret Manager · scoped versions"] -.-> API
  Secrets -.-> Worker
  Secrets -.-> Job
```

[Architecture overview](../architecture/OVERVIEW.md) ·
[Background processing](../architecture/BACKGROUND_PROCESSING.md) ·
[Deployment runbook and hosting gates](../operations/DEPLOYMENT.md)
