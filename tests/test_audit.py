"""Audit logger tests."""

from __future__ import annotations

import pytest

from backend.audit_logger import AuditLogger, AuditLoggerError, SessionAuditRecord


def test_log_and_analytics(tmp_path) -> None:
    audit = AuditLogger(db_path=tmp_path / "audit.db")
    audit.log_session(
        SessionAuditRecord(
            session_id="s1",
            risk_score=0.7,
            diagnosis="PAYMENT_FAILURE",
            selected_action="UPI_RETRY_DRAWER",
            decision_latency_ms=12.0,
            cart_value=100.0,
        )
    )
    audit.update_conversion("s1", converted=True, margin_impact=25.0)

    summary = audit.get_analytics()
    assert summary.total_sessions == 1
    assert summary.recovered_carts == 1


def test_update_unknown_session(tmp_path) -> None:
    audit = AuditLogger(db_path=tmp_path / "audit.db")
    with pytest.raises(AuditLoggerError):
        audit.update_conversion("missing", converted=True)
