"""API integration tests."""

from __future__ import annotations


def test_health(client) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_score_session_low_risk(client, low_risk_payload) -> None:
    response = client.post("/api/score-session", json=low_risk_payload)
    assert response.status_code == 200
    body = response.json()
    assert body["session_id"] == low_risk_payload["session_id"]
    assert 0.0 <= body["risk_score"] <= 1.0
    assert body["rescue_triggered"] is False
    assert body["diagnosis"] is None


def test_score_session_high_risk(client, high_risk_payload) -> None:
    response = client.post("/api/score-session", json=high_risk_payload)
    assert response.status_code == 200
    body = response.json()
    assert body["rescue_triggered"] is True
    assert body["diagnosis"] is not None
    assert body["action"] != "DO_NOTHING"


def test_score_session_validation_error(client) -> None:
    response = client.post("/api/score-session", json={"session_id": "x"})
    assert response.status_code == 422


def test_analytics_empty(client) -> None:
    response = client.get("/api/analytics")
    assert response.status_code == 200
    body = response.json()
    assert body["total_sessions"] == 0


def test_dashboard_empty(client) -> None:
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    body = response.json()
    assert body["total_sessions"] == 0
    assert body["action_breakdown"] == {}


def test_conversion_flow(client, high_risk_payload) -> None:
    score = client.post("/api/score-session", json=high_risk_payload)
    assert score.status_code == 200

    conversion = client.post(
        "/api/conversions",
        json={
            "session_id": high_risk_payload["session_id"],
            "converted": True,
            "margin_impact": 42.5,
        },
    )
    assert conversion.status_code == 200
    assert conversion.json()["converted"] is True

    analytics = client.get("/api/analytics")
    assert analytics.json()["total_sessions"] == 1


def test_conversion_unknown_session(client) -> None:
    response = client.post(
        "/api/conversions",
        json={"session_id": "missing", "converted": True},
    )
    assert response.status_code == 422


def test_holdout_overrides_action(client, high_risk_payload) -> None:
    high_risk_payload["is_holdout_control"] = True
    response = client.post("/api/score-session", json=high_risk_payload)
    assert response.status_code == 200
    assert response.json()["action"] == "DO_NOTHING"
