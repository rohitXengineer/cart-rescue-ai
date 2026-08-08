"""API key middleware tests."""

from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient


def test_api_key_required_when_configured(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    monkeypatch.setenv("API_KEY", "secret-key")
    monkeypatch.setenv("AUDIT_DB_PATH", str(tmp_path / "audit.db"))
    monkeypatch.setenv("SERVE_FRONTEND", "false")

    from backend.dependencies import get_settings_cached
    get_settings_cached.cache_clear()

    import backend.app as app_module
    importlib.reload(app_module)

    client = TestClient(app_module.app)
    response = client.get("/api/analytics")
    assert response.status_code == 401

    authed = client.get("/api/analytics", headers={"X-API-Key": "secret-key"})
    assert authed.status_code == 200

    get_settings_cached.cache_clear()
