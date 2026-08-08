"""FastAPI dependency-injection providers."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Request

from backend.agents import CartRescueDecisionEngine
from backend.audit_logger import AuditLogger
from backend.config import Settings, get_settings
from backend.ml_risk_engine import MLRiskEngine
from backend.notifications import NotificationService
from backend.services import SessionOrchestrator


@lru_cache
def get_settings_cached() -> Settings:
    return get_settings()


@lru_cache
def get_risk_engine() -> MLRiskEngine:
    return MLRiskEngine()


@lru_cache
def get_decision_engine() -> CartRescueDecisionEngine:
    return CartRescueDecisionEngine(risk_engine=get_risk_engine())


@lru_cache
def get_notification_service() -> NotificationService:
    return NotificationService()


@lru_cache
def get_audit_logger() -> AuditLogger:
    settings = get_settings_cached()
    if settings.audit_db_path is not None:
        return AuditLogger(db_path=settings.audit_db_path)
    return AuditLogger()


def get_session_orchestrator(
    risk_engine: Annotated[MLRiskEngine, Depends(get_risk_engine)],
    decision_engine: Annotated[CartRescueDecisionEngine, Depends(get_decision_engine)],
    notifications: Annotated[NotificationService, Depends(get_notification_service)],
    audit: Annotated[AuditLogger, Depends(get_audit_logger)],
    settings: Annotated[Settings, Depends(get_settings_cached)],
) -> SessionOrchestrator:
    return SessionOrchestrator(
        risk_engine=risk_engine,
        decision_engine=decision_engine,
        notifications=notifications,
        audit=audit,
        risk_threshold=settings.risk_threshold,
    )


OrchestratorDep = Annotated[SessionOrchestrator, Depends(get_session_orchestrator)]
