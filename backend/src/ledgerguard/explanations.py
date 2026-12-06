"""Render bounded statements from persisted alert and reconciliation evidence."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Annotated, Literal, Protocol
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from ledgerguard.audit_service import append_audit_event
from ledgerguard.auth import AuthPrincipal, Permission, require_permissions
from ledgerguard.db import get_db
from ledgerguard.models import (
    Alert,
    ReconciliationResult,
    ReconciliationResultTransaction,
    ReconciliationRun,
    ReconciliationRunStatus,
)
from ledgerguard.observability import current_request_id

ContextStatus = Literal["available", "missing", "ambiguous"]


class Citation(BaseModel):
    model_config = ConfigDict(frozen=True)

    record: Literal["alert", "reconciliation_result", "reconciliation_run"]
    record_id: UUID
    field: str
    value: StrictStr | StrictInt


class Statement(BaseModel):
    id: str
    text: str
    citations: tuple[Citation, ...]


class Explanation(BaseModel):
    status: Literal["explained", "abstained"]
    mode: Literal["deterministic", "provider"] = "deterministic"
    reconciliation: ContextStatus = "missing"
    reason: str | None = None
    statements: tuple[Statement, ...] = ()


class ExplanationProvider(Protocol):
    """An adapter may order supported statements by ID."""

    def order(self, evidence: Mapping[str, tuple[Citation, ...]]) -> Sequence[str]: ...


def _field(snapshot: object, path: str) -> object:
    for key in path.split("."):
        if not isinstance(snapshot, dict):
            return None
        snapshot = snapshot.get(key)
    return snapshot


def _snapshot_cutoff(alert: Alert) -> datetime | None:
    value = _field(alert.evidence, "input_cutoff_at")
    if isinstance(value, str):
        try:
            cutoff = datetime.fromisoformat(value)
            if cutoff.utcoffset() is not None:
                return cutoff
        except ValueError:
            pass
    return None


def stored_reconciliation(
    db: Session, alert: Alert
) -> tuple[ContextStatus, tuple[ReconciliationResult, ReconciliationRun] | None]:
    query = (
        select(ReconciliationResult, ReconciliationRun)
        .join(ReconciliationRun, ReconciliationRun.id == ReconciliationResult.run_id)
        .where(ReconciliationRun.status == ReconciliationRunStatus.COMPLETED)
    )
    if alert.reconciliation_result_id is not None:
        row = db.execute(
            query.where(ReconciliationResult.id == alert.reconciliation_result_id)
        ).one_or_none()
        return ("available", (row[0], row[1])) if row else ("missing", None)

    cutoff = _snapshot_cutoff(alert)
    if alert.transaction_id is None or cutoff is None:
        return "missing", None
    rows = db.execute(
        query.join(
            ReconciliationResultTransaction,
            ReconciliationResultTransaction.result_id == ReconciliationResult.id,
        )
        .where(
            ReconciliationResultTransaction.transaction_id == alert.transaction_id,
            ReconciliationRun.input_cutoff_at <= cutoff,
        )
        .order_by(ReconciliationRun.input_cutoff_at.desc(), ReconciliationResult.id)
        .limit(2)
    ).all()
    if not rows:
        return "missing", None
    if len(rows) == 2 and rows[0][1].input_cutoff_at == rows[1][1].input_cutoff_at:
        return "ambiguous", None
    return "available", (rows[0][0], rows[0][1])


def explain_alert(
    alert: Alert,
    context: ContextStatus = "missing",
    reconciliation: tuple[ReconciliationResult, ReconciliationRun] | None = None,
    provider: ExplanationProvider | None = None,
) -> Explanation:
    snapshot = alert.evidence
    paths = (
        "subject.amount",
        "subject.currency",
        "rule.code",
        "rule.version_number",
        "evaluated_inputs.metric",
        "evaluated_inputs.threshold",
        "output.reason_code",
    )
    if (
        _field(snapshot, "schema_version") != "fraud-evidence-v1"
        or alert.transaction_id is None
        or _field(snapshot, "subject.id") != str(alert.transaction_id)
        or _field(snapshot, "rule.version_id") != str(alert.rule_version_id)
        or _field(snapshot, "output.triggered") is not True
        or _field(snapshot, "output.reason_code") != alert.reason_code
        or _snapshot_cutoff(alert) is None
    ):
        return Explanation(status="abstained", reason="Stored alert evidence is insufficient.")
    citations: list[Citation] = []
    for path in paths:
        value = _field(snapshot, path)
        accepts_integer = path.startswith("evaluated_inputs.") or path == "rule.version_number"
        accepts_string = path != "rule.version_number"
        if not (
            (accepts_string and isinstance(value, str) and value.strip())
            or (accepts_integer and type(value) is int)
        ):
            return Explanation(status="abstained", reason="Stored alert evidence is insufficient.")
        assert isinstance(value, str | int)
        citations.append(
            Citation(record="alert", record_id=alert.id, field=f"evidence.{path}", value=value)
        )
    amount, currency, code, version, metric, threshold, reason = (c.value for c in citations)
    statements = [
        Statement(
            id="transaction",
            text=f"The evaluated transaction amount was {amount} {currency}.",
            citations=tuple(citations[:2]),
        ),
        Statement(
            id="rule",
            text=(
                f"Rule {code} v{version} recorded metric {metric} "
                f"against threshold {threshold} and triggered with reason {reason}."
            ),
            citations=tuple(citations[2:]),
        ),
    ]
    if reconciliation is not None and context == "available":
        result, run = reconciliation
        classification = result.classification.value
        cutoff = run.input_cutoff_at.isoformat()
        statements.append(
            Statement(
                id="reconciliation",
                text=f"Separately, reconciliation recorded {classification} at cutoff {cutoff}.",
                citations=(
                    Citation(
                        record="reconciliation_result",
                        record_id=result.id,
                        field="classification",
                        value=classification,
                    ),
                    Citation(
                        record="reconciliation_run",
                        record_id=run.id,
                        field="input_cutoff_at",
                        value=cutoff,
                    ),
                ),
            )
        )
    by_id = {statement.id: statement for statement in statements}
    if provider is not None:
        try:
            order = tuple(
                provider.order(
                    {
                        key: tuple(citation.model_copy() for citation in item.citations)
                        for key, item in by_id.items()
                    }
                )
            )
            if len(order) == len(by_id) and set(order) == set(by_id):
                return Explanation(
                    status="explained",
                    mode="provider",
                    reconciliation=context,
                    statements=tuple(by_id[key] for key in order),
                )
        except Exception:
            # Provider failure must not prevent the local explanation.
            pass
    return Explanation(status="explained", reconciliation=context, statements=tuple(statements))


def explanation_provider() -> ExplanationProvider | None:
    return None


router = APIRouter(prefix="/api/v1/fraud", tags=["fraud-monitoring"])


@router.get("/alerts/{alert_id}/explanation")
def read_explanation(
    alert_id: UUID,
    principal: Annotated[
        AuthPrincipal,
        Depends(require_permissions(Permission.ALERTS_READ, Permission.RECONCILIATION_READ)),
    ],
    db: Annotated[Session, Depends(get_db)],
    provider: Annotated[ExplanationProvider | None, Depends(explanation_provider)],
) -> Explanation:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found.")
    context, reconciliation = stored_reconciliation(db, alert)
    result = explain_alert(alert, context, reconciliation, provider)
    request_id = current_request_id()
    append_audit_event(
        db,
        action="fraud.alert.explanation.read",
        target_type="alert",
        target_id=alert.id,
        actor_user_id=principal.user_id,
        request_id=request_id,
        correlation_id=request_id,
        metadata={"schema_version": "audit-v1", "explanation_status": result.status},
    )
    db.commit()
    return result
