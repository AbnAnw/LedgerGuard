from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from ledgerguard.auth import AuthPrincipal, get_current_principal
from ledgerguard.db import get_db
from ledgerguard.explanations import explain_alert, stored_reconciliation
from ledgerguard.main import app
from ledgerguard.models import (
    Alert,
    ReconciliationClassification,
    ReconciliationResult,
    ReconciliationRun,
)


@pytest.fixture
def alert() -> Alert:
    return Alert(
        id=UUID(int=1),
        rule_version_id=UUID(int=2),
        transaction_id=UUID(int=3),
        reason_code="UNUSUAL_AMOUNT_THRESHOLD_MET",
        evidence={
            "schema_version": "fraud-evidence-v1",
            "subject": {"id": str(UUID(int=3)), "amount": "1250.000000", "currency": "USD"},
            "rule": {"code": "amount", "version_number": 2, "version_id": str(UUID(int=2))},
            "evaluated_inputs": {"metric": "1250.000000", "threshold": "1000.000000"},
            "output": {"triggered": True, "reason_code": "UNUSUAL_AMOUNT_THRESHOLD_MET"},
            "input_cutoff_at": "2026-01-20T02:00:00Z",
        },
    )


def reconciliation() -> tuple[ReconciliationResult, ReconciliationRun]:
    return (
        ReconciliationResult(
            id=UUID(int=4), classification=ReconciliationClassification.EXACT_MATCH
        ),
        ReconciliationRun(id=UUID(int=5), input_cutoff_at=datetime(2026, 1, 19, tzinfo=UTC)),
    )


def test_answerable_cites_exact_fields_and_values(alert: Alert) -> None:
    response = explain_alert(alert, "available", reconciliation())
    assert response.status == "explained"
    assert response.reconciliation == "available"
    transaction, rule, match = response.statements
    assert transaction.citations[0].value == "1250.000000"
    assert transaction.citations[0].field == "evidence.subject.amount"
    assert rule.citations[1].value == 2
    assert match.citations[0].record_id == UUID(int=4)
    assert match.citations[0].value == "exact_match"


def test_tied_reconciliation_abstains_from_choosing_a_match(alert: Alert) -> None:
    db = MagicMock(spec=Session)
    db.execute.return_value.all.return_value = [reconciliation(), reconciliation()]
    status, match = stored_reconciliation(db, alert)
    assert (status, match) == ("ambiguous", None)
    response = explain_alert(alert, status, match)
    assert response.status == "explained"
    assert response.reconciliation == "ambiguous"
    assert [statement.id for statement in response.statements] == ["transaction", "rule"]


@pytest.mark.parametrize(
    ("field", "invalid"),
    [("subject", {}), ("evaluated_inputs", {}), ("schema_version", "future"), ("output", {})],
)
def test_abstains_on_unsupported_or_missing_evidence(
    alert: Alert, field: str, invalid: object
) -> None:
    alert.evidence[field] = invalid
    provider = MagicMock()
    response = explain_alert(alert, provider=provider)
    assert response.status == "abstained"
    assert not response.statements
    provider.order.assert_not_called()


@pytest.mark.parametrize("invalid", [["invented", "rule"], ["rule", "rule"], [], RuntimeError()])
def test_invalid_provider_output_or_failure_uses_deterministic_fallback(
    alert: Alert, invalid: object
) -> None:
    provider = MagicMock()
    if isinstance(invalid, Exception):
        provider.order.side_effect = invalid
    else:
        provider.order.return_value = invalid
    assert explain_alert(alert, provider=provider) == explain_alert(alert)


def test_provider_can_order_but_cannot_change_statements(alert: Alert) -> None:
    provider = MagicMock()
    provider.order.return_value = ["rule", "transaction"]
    baseline = explain_alert(alert)
    response = explain_alert(alert, provider=provider)
    assert response.mode == "provider"
    assert response.statements == baseline.statements[::-1]


@pytest.mark.parametrize(
    ("role", "exists", "expected"),
    [
        ("operations_analyst", True, 200),
        ("auditor", True, 200),
        ("unknown", True, 403),
        ("operations_analyst", False, 404),
    ],
)
def test_explanation_api_permissions_and_missing_alert(
    alert: Alert, role: str, exists: bool, expected: int
) -> None:
    db = MagicMock(spec=Session)
    db.get.return_value = alert if exists else None
    db.execute.return_value.all.return_value = []
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_principal] = lambda: AuthPrincipal(
        user_id=UUID(int=6),
        session_id=UUID(int=7),
        email="test@ledgerguard.invalid",
        display_name="Synthetic Reviewer",
        roles=(role,),
    )
    try:
        with TestClient(app) as client:
            response = client.get(f"/api/v1/fraud/alerts/{alert.id}/explanation")
        assert response.status_code == expected
        if expected == 200:
            assert response.json()["reconciliation"] == "missing"
            assert response.json()["mode"] == "deterministic"
            db.commit.assert_called_once()
            assert db.add.call_args.args[0].action == "fraud.alert.explanation.read"
    finally:
        app.dependency_overrides.clear()
