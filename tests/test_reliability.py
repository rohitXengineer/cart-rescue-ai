import os
from concurrent.futures import ThreadPoolExecutor

import pytest

from backend.audit_logger import AuditLogger


def test_two_sided_probability():
    p = AuditLogger._compute_conversion_p_value
    assert p(51, 100, 49, 100) == pytest.approx(0.777297, abs=1e-5)
    assert p(60, 100, 40, 100) == pytest.approx(0.004678, abs=1e-5)
    assert p(0, 0, 0, 0) == 1


def test_claim_race(temp_audit_db):
    audit = AuditLogger(temp_audit_db)
    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sum(pool.map(lambda _: audit.claim_notification("one", "email"), range(12))) == 1
    assert not AuditLogger(temp_audit_db).claim_notification("one", "sms")


def test_replay(client, high_risk_payload):
    score = "/api/score-session"
    assert client.post(score, json=high_risk_payload).is_success
    body = dict(session_id=high_risk_payload["session_id"], converted=True, margin_impact=12)
    assert client.post("/api/conversions", json=body).is_success
    assert client.post(score, json=high_risk_payload).is_success
    data = client.get("/api/v1/audit-log").json()
    assert len(data["sessions"]) == 1
    row = data["sessions"][0]
    assert row["converted"] and row["margin_impact"] == 12.0


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="requires disposable PostgreSQL")
def test_postgres(monkeypatch, tmp_path):
    from uuid import uuid4
    from backend.audit_logger import SessionAuditRecord

    monkeypatch.setenv("CART_DATABASE_URL", os.environ["TEST_POSTGRES_URL"])
    audit = AuditLogger(tmp_path / "unused.db")
    key = uuid4().hex
    assert audit.claim_notification(key, "email")
    assert not AuditLogger().claim_notification(key, "sms")
    audit.log_session(SessionAuditRecord(session_id=key, risk_score=0.8, diagnosis="test",
        selected_action="test", decision_latency_ms=5, is_holdout_control=False))
    audit.update_conversion(key, True, 5.0)
    assert audit.get_session_timeline(key)["converted"]
    assert audit.get_analytics().total_sessions >= 1
    audit.get_business_insights()
    audit.get_dashboard_metrics()


def test_notification_consent_and_replay(high_risk_payload, temp_audit_db):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from backend.schemas import ClickstreamPayload
    from backend.services import SessionOrchestrator

    provider = Mock()
    service = SessionOrchestrator(None, None, provider, AuditLogger(temp_audit_db))
    payload = ClickstreamPayload(**high_risk_payload)
    outcome = SimpleNamespace(channel_used="email")

    def notify():
        service._maybe_notify(payload, "test", "test", outcome)

    notify()
    provider.send_email.assert_not_called()
    payload.consent_email = True
    notify()
    notify()
    provider.send_email.assert_called_once()
