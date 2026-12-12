"""Business-logic orchestration for session scoring and rescue decisions."""

from __future__ import annotations

import logging
import time
from typing import Any, Final, Optional

from backend.agents import (
    AgentError,
    CartEconomics,
    CartRescueDecisionEngine,
    CustomerProfile,
    DecisionOutcome,
    Diagnosis,
    InvalidSessionError,
    RemediationAction,
    SessionContext,
)
from backend.audit_logger import AuditLogger, AuditLoggerError, SessionAuditRecord
from backend.ml_risk_engine import (
    ClickstreamFeatures,
    InvalidFeatureError,
    MLRiskEngine,
    ModelNotReadyError,
)
from backend.notifications import NotificationService
from backend.schemas import (
    AnalyticsResponse,
    ClickstreamPayload,
    ConversionUpdateResponse,
    DashboardResponse,
    ScoreSessionResponse,
)

logger = logging.getLogger(__name__)

RISK_INTERVENTION_THRESHOLD: Final[float] = 0.65


class SessionOrchestrator:
    """
    Coordinates ML scoring, multi-agent decisions, audit logging, and
    outbound notifications for a single checkout session.
    """

    def __init__(
        self,
        risk_engine: MLRiskEngine,
        decision_engine: CartRescueDecisionEngine,
        notifications: NotificationService,
        audit: AuditLogger,
        risk_threshold: float = RISK_INTERVENTION_THRESHOLD,
    ) -> None:
        self._risk_engine = risk_engine
        self._decision_engine = decision_engine
        self._notifications = notifications
        self._audit = audit
        self._risk_threshold = risk_threshold

    def score_session(self, payload: ClickstreamPayload, background=None) -> ScoreSessionResponse:
        """Score a session and optionally trigger the rescue pipeline."""
        started = time.perf_counter()

        features = ClickstreamFeatures(
            time_on_page=payload.time_on_page,
            idle_time=payload.idle_time,
            payment_failures=payload.payment_failures,
            cart_value=payload.cart_value,
            viewed_shipping=payload.viewed_shipping,
            cost_basis=payload.cost_basis,
            segment=getattr(payload, "segment", "standard"),
        )

        try:
            ml_result = self._risk_engine.predict_with_confidence(features)
            risk_score = ml_result["probability"]
            confidence_score = ml_result.get("confidence_score", 0.5)
            confidence_lower = ml_result.get("confidence_lower", 0.0)
            confidence_upper = ml_result.get("confidence_upper", 1.0)
            model_version = ml_result.get("model_version", "2.0.0")
        except (InvalidFeatureError, ModelNotReadyError) as exc:
            raise InvalidSessionError(str(exc)) from exc

        diagnosis: Optional[str] = None
        action = RemediationAction.DO_NOTHING.value
        rescue_triggered = risk_score > self._risk_threshold

        outcome: DecisionOutcome | None = None
        if rescue_triggered:
            outcome = self._run_rescue_pipeline(payload, features, risk_score, confidence_score)
            diagnosis = outcome.diagnosis.value
            action = self._resolve_action(outcome, payload.is_holdout_control)
            self._log_decision(payload, risk_score, diagnosis, action, started, outcome, confidence_score, features)
            if background is None:
                self._maybe_notify(payload, action, diagnosis, outcome)
            else:
                background.add_task(self._maybe_notify, payload, action, diagnosis, outcome)

        else:
            self._log_decision(payload, risk_score, "LOW_RISK", action, started, None, confidence_score, features)

        decision_latency_ms = (time.perf_counter() - started) * 1000

        logger.info(
            "Session %s scored: risk=%.3f action=%s latency=%.1fms confidence=%.3f",
            payload.session_id,
            risk_score,
            action,
            decision_latency_ms,
            confidence_score,
        )

        return ScoreSessionResponse(
            session_id=payload.session_id,
            risk_score=round(risk_score, 4),
            diagnosis=diagnosis,
            action=action,
            decision_latency_ms=round(decision_latency_ms, 2),
            rescue_triggered=rescue_triggered,
            confidence_score=round(confidence_score, 3),
            confidence_lower=round(confidence_lower, 3),
            confidence_upper=round(confidence_upper, 3),
            model_version=model_version,
            incremental_margin_impact=round(outcome.incremental_margin_impact, 4) if outcome else 0.0,
            expected_discount_cost=round(outcome.expected_discount_cost, 4) if outcome else 0.0,
            expected_recovery_value=round(outcome.expected_recovery_value, 4) if outcome else 0.0,
            self_check_passed=outcome.self_check_passed if outcome else True,
            self_check_notes=outcome.self_check_notes if outcome else [],
            channel_used=outcome.channel_used if outcome else "none",
            cost_per_decision_usd=outcome.cost_per_decision_usd if outcome else 0.001,
        )

    def get_analytics(self) -> AnalyticsResponse:
        """Build the analytics dashboard payload."""
        try:
            summary = self._audit.get_analytics()
        except AuditLoggerError as exc:
            raise AgentError(str(exc)) from exc

        return AnalyticsResponse(
            total_sessions=summary.total_sessions,
            recovered_carts=summary.recovered_carts,
            recovered_revenue=round(summary.recovered_revenue, 2),
            saved_margin=round(summary.saved_margin, 2),
            holdout_margin_lift=round(summary.holdout_margin_lift, 2),
            average_latency=round(summary.average_latency, 2),
        )

    def get_dashboard(self) -> DashboardResponse:
        """Build extended dashboard metrics."""
        try:
            metrics = self._audit.get_dashboard_metrics()
            holdout = self._audit.compute_holdout_margin_lift()
        except AuditLoggerError as exc:
            raise AgentError(str(exc)) from exc

        return DashboardResponse(
            total_sessions=metrics.total_sessions,
            converted_sessions=metrics.converted_sessions,
            conversion_rate=round(metrics.conversion_rate, 4),
            avg_risk_score=round(metrics.avg_risk_score, 4),
            avg_decision_latency_ms=round(metrics.avg_decision_latency_ms, 2),
            holdout_sessions=metrics.holdout_sessions,
            treatment_sessions=metrics.treatment_sessions,
            action_breakdown=metrics.action_breakdown,
            diagnosis_breakdown=metrics.diagnosis_breakdown,
            holdout_margin_lift=round(holdout.margin_lift, 2),
            treatment_conversion_rate=round(holdout.treatment_conversion_rate, 4),
            control_conversion_rate=round(holdout.control_conversion_rate, 4),
        )

    def record_conversion(
        self,
        session_id: str,
        converted: bool,
        margin_impact: float = 0.0,
    ) -> ConversionUpdateResponse:
        """Update conversion status for a previously scored session."""
        try:
            self._audit.update_conversion(session_id, converted, margin_impact)
        except AuditLoggerError as exc:
            raise InvalidSessionError(str(exc)) from exc

        return ConversionUpdateResponse(
            session_id=session_id,
            converted=converted,
            margin_impact=margin_impact,
        )

    def _run_rescue_pipeline(
        self,
        payload: ClickstreamPayload,
        features: ClickstreamFeatures,
        risk_score: float,
        confidence_score: float = 0.5,
    ) -> DecisionOutcome:
        context = SessionContext(
            features=features,
            customer=CustomerProfile(
                customer_id=payload.customer_id,
                eligible=payload.customer_eligible,
                discount_budget_remaining=payload.discount_budget_remaining,
                segment=getattr(payload, "segment", "standard"),
                consent_email=getattr(payload, "consent_email", True),
                consent_sms=getattr(payload, "consent_sms", True),
                consent_whatsapp=getattr(payload, "consent_whatsapp", False),
                consent_push=getattr(payload, "consent_push", True),
                dnd_status=getattr(payload, "dnd_status", False),
            ),
            economics=CartEconomics(
                cart_value=payload.cart_value,
                cost_basis=payload.cost_basis,
            ),
            abandonment_probability=risk_score,
        )
        try:
            outcome = self._decision_engine.decide(context)
            self._decision_engine.remediation_agent.record_outcome(outcome.action.value, False)
            return outcome
        except InvalidSessionError:
            raise
        except AgentError as exc:
            raise AgentError(f"Decision engine failed: {exc}") from exc

    def _resolve_action(self, outcome: DecisionOutcome, is_holdout: bool) -> str:
        if is_holdout:
            logger.info("Holdout control — overriding action to DO_NOTHING.")
            return RemediationAction.DO_NOTHING.value
        return outcome.action.value

    def _log_decision(
        self,
        payload: ClickstreamPayload,
        risk_score: float,
        diagnosis: str,
        action: str,
        started: float,
        outcome: DecisionOutcome | None = None,
        confidence_score: float = 0.5,
        features: ClickstreamFeatures | None = None,
    ) -> None:
        timeline = self._build_session_timeline(payload, risk_score, diagnosis, action, outcome, features)
        record = SessionAuditRecord(
            session_id=payload.session_id,
            risk_score=risk_score,
            diagnosis=diagnosis,
            selected_action=action,
            decision_latency_ms=(time.perf_counter() - started) * 1000,
            is_holdout_control=payload.is_holdout_control,
            cart_value=payload.cart_value,
            confidence_score=confidence_score,
            top_features=outcome.top_features if outcome else {},
            self_check_passed=outcome.self_check_passed if outcome else True,
            channel_used=outcome.channel_used if outcome and not payload.is_holdout_control else "none",
            incremental_margin=outcome.incremental_margin_impact if outcome and not payload.is_holdout_control else 0,
            discount_cost=outcome.expected_discount_cost if outcome and not payload.is_holdout_control else 0,
            recovery_value=outcome.expected_recovery_value if outcome and not payload.is_holdout_control else 0,
            session_timeline=timeline,
        )
        try:
            self._audit.log_session(record)
        except AuditLoggerError as exc:
            logger.error("Audit log write failed")
            raise

    @staticmethod
    def _build_session_timeline(
        payload: ClickstreamPayload,
        risk_score: float,
        diagnosis: str,
        action: str,
        outcome: DecisionOutcome | None,
        features: ClickstreamFeatures | None = None,
    ) -> list[dict[str, Any]]:
        timeline: list[dict[str, Any]] = [
            {"step": "Session Started", "time": "", "type": "event"},
            {"step": "Product Viewed", "time": "", "type": "customer"},
        ]
        if payload.cart_value > 0:
            timeline.append({"step": "Added to Cart", "time": "", "type": "customer"})
        if features and features.time_on_page > 30:
            timeline.append({"step": "Browsing Products", "time": "", "type": "customer", "detail": f"{features.time_on_page:.0f}s on page"})
        timeline.append({"step": "Checkout Started", "time": "", "type": "customer"})
        if getattr(payload, "payment_failures", 0) > 0:
            timeline.append({"step": f"Payment Failed ({payload.payment_failures}x)", "time": "", "type": "customer"})
        if getattr(payload, "viewed_shipping", False):
            timeline.append({"step": "Viewed Shipping Charges", "time": "", "type": "customer"})
        if risk_score > 0.65:
            timeline.append({"step": "AI Detecting Risk...", "time": "", "type": "ai"})
            timeline.append({"step": f"Risk: {(risk_score * 100):.0f}%", "time": "", "type": "ai"})
            timeline.append({"step": f"Diagnosis: {diagnosis.replace('_', ' ').title()}", "time": "", "type": "ai"})
            if outcome:
                timeline.append({"step": f"Recommendation: {action.replace('_', ' ').title()}", "time": "", "type": "ai", "detail": outcome.rationale or ""})
        elif action != RemediationAction.DO_NOTHING.value:
            timeline.append({"step": "AI Triggered", "time": "", "type": "ai"})
            timeline.append({"step": f"Recommendation: {action.replace('_', ' ').title()}", "time": "", "type": "ai"})
        timeline.append({"step": "Journey Complete", "time": "", "type": "outcome"})
        return timeline

    def _maybe_notify(
        self,
        payload: ClickstreamPayload,
        action: str,
        diagnosis: str,
        outcome: DecisionOutcome | None = None,
    ) -> None:
        if action == RemediationAction.DO_NOTHING.value:
            return

        channel = outcome.channel_used if outcome else "in_app"
        message = self._build_notification_message(action, diagnosis, payload.cart_value)

        if channel == "email" and payload.email and payload.consent_email:
            send = self._notifications.send_email
            args = (payload.email, "Complete your cart", message)
        elif channel == "sms" and payload.phone and payload.consent_sms and not payload.dnd_status:
            send = self._notifications.send_sms
            args = (payload.phone, message)
        elif channel == "whatsapp" and payload.phone and payload.consent_whatsapp and not payload.dnd_status:
            send = self._notifications.send_whatsapp
            args = (payload.phone, message)
        else:
            return

        if not self._audit.claim_notification(payload.session_id, channel):
            return
        result = send(*args)
        logger.info("Notification channel=%s success=%s", channel, result.success)

    @staticmethod
    def _build_notification_message(action: str, diagnosis: str, cart_value: float) -> str:
        if action == RemediationAction.UPI_RETRY_DRAWER.value:
            return (
                "We noticed a payment issue with your cart. "
                "Open the checkout page to retry via UPI — your items are reserved."
            )
        if action == RemediationAction.EXPRESS_DELIVERY_WAIVER.value:
            return (
                f"Good news! We're waiving express delivery fees on your "
                f"${cart_value:.2f} cart. Complete checkout now to claim it."
            )
        if action == RemediationAction.TARGETED_DISCOUNT.value:
            return (
                f"Still deciding? Here's 5% off your ${cart_value:.2f} cart. "
                f"Use code RESCUE5 at checkout."
            )
        return f"Cart rescue notice ({diagnosis})."
