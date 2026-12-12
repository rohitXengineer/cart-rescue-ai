"""Pydantic request/response models for the Cart Rescue AI API."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ClickstreamPayload(BaseModel):
    """Clickstream and commercial context for a checkout session."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(..., min_length=1, description="Unique session identifier.")
    time_on_page: float = Field(..., ge=0, description="Active time on page in seconds.")
    idle_time: float = Field(..., ge=0, description="Idle time in seconds.")
    payment_failures: int = Field(..., ge=0, description="Count of failed payment attempts.")
    cart_value: float = Field(..., ge=0, description="Current cart value.")
    viewed_shipping: bool = Field(..., description="Whether the shopper viewed shipping info.")
    cost_basis: float = Field(..., ge=0, description="Total cost basis for margin checks.")
    customer_id: str = Field(default="anonymous", min_length=1)
    customer_eligible: bool = True
    discount_budget_remaining: float = Field(default=100.0, ge=0)
    is_holdout_control: bool = False
    email: Optional[str] = Field(default=None, description="Email for rescue notifications.")
    phone: Optional[str] = Field(default=None, description="Phone/WhatsApp for rescue notifications.")
    segment: str = Field(default="standard", description="Customer segment.")
    consent_email: bool = Field(default=False, description="Email consent.")
    consent_sms: bool = Field(default=False, description="SMS consent.")
    consent_whatsapp: bool = Field(default=False, description="WhatsApp consent.")
    consent_push: bool = Field(default=True, description="Push notification consent.")
    dnd_status: bool = Field(default=False, description="DND status for SMS.")


class EventPayload(BaseModel):
    """Single event for real-time ingest via `/api/v1/event`."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(..., min_length=1)
    type: str = Field(..., description="Event type: page_view|idle|cart_update|payment_attempt|view_shipping")
    # Optional event fields depending on type
    duration: Optional[float] = Field(default=None, ge=0)
    cart_value: Optional[float] = Field(default=None, ge=0)
    success: Optional[bool] = None


class EvaluateSessionPayload(BaseModel):
    """Request to evaluate session using stored features (or provided overrides)."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(..., min_length=1)
    cost_basis: float = Field(default=0.0, ge=0)
    customer_id: str = Field(default="anonymous", min_length=1)
    customer_eligible: bool = True
    discount_budget_remaining: float = Field(default=100.0, ge=0)
    is_holdout_control: bool = False
    email: Optional[str] = None
    phone: Optional[str] = None


class ScoreSessionResponse(BaseModel):
    """Response from ``POST /api/score-session``."""

    session_id: str
    risk_score: float = Field(..., ge=0, le=1)
    diagnosis: Optional[str] = None
    action: str
    decision_latency_ms: float = Field(..., ge=0)
    rescue_triggered: bool
    confidence_score: float = Field(default=0.5, ge=0, le=1)
    confidence_lower: float = Field(default=0.0, ge=0, le=1)
    confidence_upper: float = Field(default=1.0, ge=0, le=1)
    model_version: str = Field(default="2.0.0")
    incremental_margin_impact: float = Field(default=0.0, description="Expected incremental margin from the chosen action.")
    expected_discount_cost: float = Field(default=0.0, description="Expected cost of the intervention.")
    expected_recovery_value: float = Field(default=0.0, description="Expected recovered cart value.")
    self_check_passed: bool = Field(default=True, description="Whether the decision passed self-validation.")
    self_check_notes: list[str] = Field(default_factory=list, description="Self-check validation notes.")
    channel_used: str = Field(default="none", description="Notification channel selected based on consent.")
    cost_per_decision_usd: float = Field(default=0.001, description="Estimated compute cost for this decision.")


class AnalyticsResponse(BaseModel):
    """Response from ``GET /api/analytics``."""

    total_sessions: int
    recovered_carts: int
    recovered_revenue: float
    saved_margin: float
    holdout_margin_lift: float
    average_latency: float


class ConversionUpdatePayload(BaseModel):
    """Request body for ``POST /api/conversions``."""

    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(..., min_length=1)
    converted: bool
    margin_impact: float = Field(default=0.0)


class ConversionUpdateResponse(BaseModel):
    """Response from ``POST /api/conversions``."""

    session_id: str
    converted: bool
    margin_impact: float


class DashboardResponse(BaseModel):
    """Extended dashboard metrics."""

    total_sessions: int
    converted_sessions: int
    conversion_rate: float
    avg_risk_score: float
    avg_decision_latency_ms: float
    holdout_sessions: int
    treatment_sessions: int
    action_breakdown: dict[str, int]
    diagnosis_breakdown: dict[str, int]
    holdout_margin_lift: float
    treatment_conversion_rate: float
    control_conversion_rate: float
    holdout_validation_p_value: float = Field(default=1.0, description="P-value for holdout vs treatment conversion.")
    holdout_validation_significant: bool = Field(default=False, description="Whether holdout result is statistically significant.")
    incremental_margin_saved: float = Field(default=0.0, description="Total incremental margin saved by AI interventions.")
    avg_discount_per_recovery: float = Field(default=0.0, description="Average discount cost per recovered cart.")
    consent_compliance_rate: float = Field(default=1.0, description="Rate of respecting user channel preferences.")


class ErrorResponse(BaseModel):
    """Standard API error envelope."""

    detail: str
    error_code: str
