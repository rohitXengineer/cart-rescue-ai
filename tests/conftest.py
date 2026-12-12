"""Shared test fixtures."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Ensure tests use isolated DB and no API key
os.environ.pop("CART_DATABASE_URL", None)
os.environ["API_KEY"] = ""
os.environ.setdefault("AUDIT_DB_PATH", "")


@pytest.fixture
def temp_audit_db(tmp_path: Path) -> Path:
    return tmp_path / "test_audit.db"


@pytest.fixture
def client(temp_audit_db: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("AUDIT_DB_PATH", str(temp_audit_db))
    monkeypatch.setenv("API_KEY", "")
    monkeypatch.setenv("SERVE_FRONTEND", "false")

    import importlib
    import sys

    from backend.dependencies import (
        get_audit_logger,
        get_decision_engine,
        get_notification_service,
        get_risk_engine,
        get_settings_cached,
    )

    get_settings_cached.cache_clear()
    get_risk_engine.cache_clear()
    get_decision_engine.cache_clear()
    get_notification_service.cache_clear()
    get_audit_logger.cache_clear()

    if "backend.app" in sys.modules:
        import backend.app as app_module
        importlib.reload(app_module)
    else:
        import backend.app as app_module

    with TestClient(app_module.app) as test_client:
        yield test_client

    get_settings_cached.cache_clear()
    get_risk_engine.cache_clear()
    get_decision_engine.cache_clear()
    get_notification_service.cache_clear()
    get_audit_logger.cache_clear()


@pytest.fixture
def high_risk_payload() -> dict:
    return {
        "session_id": "sess-high-risk",
        "time_on_page": 400.0,
        "idle_time": 350.0,
        "payment_failures": 3,
        "cart_value": 320.0,
        "viewed_shipping": False,
        "cost_basis": 200.0,
        "email": "shopper@example.com",
        "phone": "+15551234567",
    }


@pytest.fixture
def low_risk_payload() -> dict:
    return {
        "session_id": "sess-low-risk",
        "time_on_page": 120.0,
        "idle_time": 20.0,
        "payment_failures": 0,
        "cart_value": 45.0,
        "viewed_shipping": True,
        "cost_basis": 30.0,
    }
