"""
Cart Rescue AI — FastAPI application entry point.

Run locally::

    uvicorn backend.app:app --reload --app-dir .
"""

from __future__ import annotations

import logging
import json
import time
from fastapi import BackgroundTasks
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.agents import AgentError, InvalidSessionError
from backend.audit_logger import AuditLoggerError
from backend.config import get_settings
from backend.dependencies import OrchestratorDep, get_audit_logger, get_decision_engine, get_risk_engine
from backend.middleware import APIKeyMiddleware
from backend.ml_risk_engine import InvalidFeatureError, MLRiskEngineError
from backend.schemas import (
    AnalyticsResponse,
    ConversionUpdatePayload,
    ConversionUpdateResponse,
    DashboardResponse,
    ErrorResponse,
    ScoreSessionResponse,
)
from backend.schemas import ClickstreamPayload, EventPayload, EvaluateSessionPayload
from backend import data_pipeline

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Application lifespan — warm singletons at startup
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level, logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    logger.info("Warming Cart Rescue AI services…")
    get_risk_engine()
    get_decision_engine()
    get_audit_logger()
    logger.info("Cart Rescue AI ready.")
    yield
    logger.info("Cart Rescue AI shutting down.")


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Cart Rescue AI",
    description="ML-powered cart abandonment detection and multi-agent rescue engine.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(get_settings().cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(APIKeyMiddleware)


@app.middleware("http")
async def measure_request(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        logger.info(json.dumps({
            "event": "http_request",
            "route": getattr(request.scope.get("route"), "path", "unknown"),
            "status": status,
            "duration_ms": round((time.perf_counter() - start) * 1000, 2),
        }))


# ---------------------------------------------------------------------------
# Exception handlers
# ---------------------------------------------------------------------------


@app.exception_handler(InvalidSessionError)
async def invalid_session_handler(_: Request, exc: InvalidSessionError) -> JSONResponse:
    logger.warning("Invalid session input: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=ErrorResponse(detail=str(exc), error_code="INVALID_SESSION").model_dump(),
    )


@app.exception_handler(InvalidFeatureError)
async def invalid_feature_handler(_: Request, exc: InvalidFeatureError) -> JSONResponse:
    logger.warning("Invalid ML features: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=ErrorResponse(detail=str(exc), error_code="INVALID_FEATURES").model_dump(),
    )


@app.exception_handler(AgentError)
async def agent_error_handler(_: Request, exc: AgentError) -> JSONResponse:
    logger.error("Agent pipeline error: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(detail=str(exc), error_code="AGENT_ERROR").model_dump(),
    )


@app.exception_handler(MLRiskEngineError)
async def ml_error_handler(_: Request, exc: MLRiskEngineError) -> JSONResponse:
    logger.error("ML engine error: %s", exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(detail=str(exc), error_code="ML_ERROR").model_dump(),
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    logger.warning("Request validation failed")
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=ErrorResponse(
            detail="Request validation failed.",
            error_code="VALIDATION_ERROR",
        ).model_dump()
        | {"errors": [{"loc": e["loc"], "type": e["type"]} for e in exc.errors()]},
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server error")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            detail="An unexpected error occurred.",
            error_code="INTERNAL_ERROR",
        ).model_dump(),
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok"}


@app.post(
    "/api/score-session",
    response_model=ScoreSessionResponse,
    tags=["rescue"],
    summary="Score a checkout session and trigger rescue if high-risk",
)
def score_session(
    background: BackgroundTasks,
    payload: ClickstreamPayload,
    orchestrator: OrchestratorDep,
) -> ScoreSessionResponse:
    """
    Score clickstream features with ``MLRiskEngine``.

    When abandonment risk exceeds the configured threshold (default **0.65**),
    the multi-agent decision engine runs, the outcome is audit-logged, and
    notifications are dispatched when contact details and action type warrant it.
    """
    return orchestrator.score_session(payload, background)


# --- v1 aliases for backwards/externally-specified API surface
@app.post("/api/v1/score-session", response_model=ScoreSessionResponse, tags=["rescue"])  # pragma: no cover
def score_session_v1(background: BackgroundTasks, payload: ClickstreamPayload, orchestrator: OrchestratorDep) -> ScoreSessionResponse:
    return orchestrator.score_session(payload, background)


@app.post(
    "/api/conversions",
    response_model=ConversionUpdateResponse,
    tags=["rescue"],
    summary="Record checkout conversion for a scored session",
)
async def record_conversion(
    payload: ConversionUpdatePayload,
    orchestrator: OrchestratorDep,
) -> ConversionUpdateResponse:
    """Mark a session as converted (or not) and record margin impact."""
    return orchestrator.record_conversion(
        session_id=payload.session_id,
        converted=payload.converted,
        margin_impact=payload.margin_impact,
    )


@app.post("/api/v1/conversions", response_model=ConversionUpdateResponse, tags=["rescue"])  # pragma: no cover
async def record_conversion_v1(payload: ConversionUpdatePayload, orchestrator: OrchestratorDep) -> ConversionUpdateResponse:
    return orchestrator.record_conversion(
        session_id=payload.session_id,
        converted=payload.converted,
        margin_impact=payload.margin_impact,
    )


@app.get(
    "/api/analytics",
    response_model=AnalyticsResponse,
    tags=["analytics"],
    summary="Rescue programme analytics dashboard",
)
async def analytics(orchestrator: OrchestratorDep) -> AnalyticsResponse:
    """Return aggregate rescue metrics from the audit store."""
    return orchestrator.get_analytics()


@app.get("/api/v1/analytics", response_model=AnalyticsResponse, tags=["analytics"])  # pragma: no cover
async def analytics_v1(orchestrator: OrchestratorDep) -> AnalyticsResponse:
    return orchestrator.get_analytics()


@app.get(
    "/api/dashboard",
    response_model=DashboardResponse,
    tags=["analytics"],
    summary="Extended dashboard metrics with breakdowns",
)
async def dashboard(orchestrator: OrchestratorDep) -> DashboardResponse:
    """Return detailed KPIs, action/diagnosis breakdowns, and holdout analysis."""
    return orchestrator.get_dashboard()


@app.get("/api/v1/dashboard", response_model=DashboardResponse, tags=["analytics"])  # pragma: no cover
async def dashboard_v1(orchestrator: OrchestratorDep) -> DashboardResponse:
    return orchestrator.get_dashboard()


@app.get(
    "/api/v1/audit-log",
    tags=["analytics"],
    summary="Recent rescue decisions for the admin dashboard",
)
async def recent_audit_log(limit: int = 20) -> dict:
    """Return the most recent rescue sessions from the audit store."""
    audit = get_audit_logger()
    try:
        with audit._connection() as conn:
            rows = conn.execute(
                """
                SELECT session_id, timestamp, risk_score, diagnosis, selected_action,
                       is_holdout_control, converted, margin_impact, decision_latency_ms, cart_value,
                       confidence_score
                FROM rescue_sessions
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (max(1, min(limit, 100)),),
            ).fetchall()
    except Exception as exc:
        return JSONResponse(status_code=500, content={"detail": "Storage unavailable"})

    return {
        "sessions": [
            {
                "session_id": row["session_id"],
                "timestamp": row["timestamp"],
                "risk_score": row["risk_score"],
                "diagnosis": row["diagnosis"],
                "selected_action": row["selected_action"],
                "is_holdout_control": bool(row["is_holdout_control"]),
                "converted": bool(row["converted"]),
                "margin_impact": row["margin_impact"],
                "decision_latency_ms": row["decision_latency_ms"],
                "cart_value": row["cart_value"],
                "confidence_score": row["confidence_score"],
            }
            for row in rows
        ]
    }


@app.get("/api/v1/active-sessions", tags=["monitor"])  # pragma: no cover
async def get_active_sessions() -> dict:
    """Return all active sessions currently tracked in the session store."""
    from backend.data_pipeline import DEFAULT_SESSION_STORE

    sessions = []
    for state in DEFAULT_SESSION_STORE.get_all_sessions():
        sessions.append(
            {
                "session_id": state.session_id,
                "time_on_page": state.time_on_page,
                "idle_time": state.idle_time,
                "payment_failures": state.payment_failures,
                "cart_value": state.cart_value,
                "viewed_shipping": state.viewed_shipping,
                "last_event_ts": state.last_event_ts,
            }
        )
    return {"sessions": sessions}


@app.post(
    "/api/v1/event",
    tags=["ingest"],
    summary="Ingest a single clickstream/cart/payment event in real time.",
)
async def ingest_event(payload: EventPayload) -> dict:
    """Accept a single event and update the in-memory session store.

    Returns the current aggregated feature vector for the session.
    """
    event = {"type": payload.type}
    if payload.duration is not None:
        event["duration"] = payload.duration
    if payload.cart_value is not None:
        event["cart_value"] = payload.cart_value
    if payload.success is not None:
        event["success"] = payload.success

    features = data_pipeline.ingest_event(payload.session_id, event)
    return {"session_id": payload.session_id, "features": features.to_dict()}


@app.post(
    "/api/v1/evaluate-session",
    response_model=ScoreSessionResponse,
    tags=["rescue"],
    summary="Evaluate a stored session and return risk, diagnosis and action",
)
def evaluate_session(
    background: BackgroundTasks,
    payload: EvaluateSessionPayload, orchestrator: OrchestratorDep
) -> ScoreSessionResponse:
    """Use stored session features (or return 404) to run the normal scoring pipeline.

    Caller may override customer/economics fields via the request body.
    """
    features = data_pipeline.DEFAULT_SESSION_STORE.get_features(payload.session_id)
    if features is None:
        return JSONResponse(status_code=404, content={"detail": "Session not found"})

    click = ClickstreamPayload(
        session_id=payload.session_id,
        time_on_page=features.time_on_page,
        idle_time=features.idle_time,
        payment_failures=features.payment_failures,
        cart_value=features.cart_value,
        viewed_shipping=features.viewed_shipping,
        cost_basis=payload.cost_basis,
        customer_id=payload.customer_id,
        customer_eligible=payload.customer_eligible,
        discount_budget_remaining=payload.discount_budget_remaining,
        is_holdout_control=payload.is_holdout_control,
        email=payload.email,
        phone=payload.phone,
    )

    return orchestrator.score_session(click, background)


@app.get(
    "/api/v1/session/{session_id}/timeline",
    tags=["analytics"],
    summary="Full AI decision timeline for a session",
)
async def session_timeline(session_id: str) -> dict:
    """Return the full journey, AI reasoning, and outcome for a session."""
    audit = get_audit_logger()
    try:
        data = audit.get_session_timeline(session_id)
    except AuditLoggerError as exc:
        return JSONResponse(status_code=404, content={"detail": str(exc)})
    return data


@app.get(
    "/api/v1/business-insights",
    tags=["analytics"],
    summary="Actionable merchant insights from session data",
)
async def business_insights() -> dict:
    """Return insights, diagnosis breakdown, and action effectiveness."""
    audit = get_audit_logger()
    try:
        return audit.get_business_insights()
    except AuditLoggerError as exc:
        return JSONResponse(status_code=500, content={"detail": "Storage unavailable"})


# ---------------------------------------------------------------------------
# Frontend static files (production)
# ---------------------------------------------------------------------------

def _mount_frontend() -> None:
    settings = get_settings()
    if not settings.serve_frontend or not settings.frontend_dist.is_dir():
        return

    assets_dir = settings.frontend_dist / "assets"
    if assets_dir.is_dir() and "assets" not in {route.name for route in app.routes if hasattr(route, "name")}:
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    existing_paths = {
        getattr(route, "path", None)
        for route in app.routes
        if getattr(route, "path", None) == "/{full_path:path}"
    }
    if existing_paths:
        return

    @app.get("/{full_path:path}", include_in_schema=False, response_model=None)
    async def serve_spa(full_path: str) -> Response:
        """Serve the React SPA; unknown paths fall back to index.html."""
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})

        candidate = settings.frontend_dist / full_path
        if full_path and candidate.resolve().is_relative_to(settings.frontend_dist.resolve()) and candidate.is_file():
            return FileResponse(candidate)

        index = settings.frontend_dist / "index.html"
        if index.is_file():
            return FileResponse(index)

        return JSONResponse(status_code=404, content={"detail": "Frontend not built."})


_mount_frontend()
