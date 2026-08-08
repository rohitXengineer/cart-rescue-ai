"""Multi-agent decision engine tests."""

from __future__ import annotations

from backend.agents import (
    CartEconomics,
    CartRescueDecisionEngine,
    CustomerProfile,
    Diagnosis,
    RemediationAction,
    SessionContext,
)
from backend.ml_risk_engine import ClickstreamFeatures


def test_payment_failure_triggers_upi_retry() -> None:
    engine = CartRescueDecisionEngine()
    context = SessionContext(
        features=ClickstreamFeatures(
            time_on_page=240,
            idle_time=60,
            payment_failures=3,
            cart_value=150.0,
            viewed_shipping=True,
        ),
        customer=CustomerProfile(customer_id="c1"),
        economics=CartEconomics(cart_value=150.0, cost_basis=90.0),
        abandonment_probability=0.8,
    )
    outcome = engine.decide(context)
    assert outcome.diagnosis is Diagnosis.PAYMENT_FAILURE
    assert outcome.action is RemediationAction.UPI_RETRY_DRAWER


def test_high_shipping_triggers_waiver() -> None:
    engine = CartRescueDecisionEngine()
    context = SessionContext(
        features=ClickstreamFeatures(
            time_on_page=180,
            idle_time=120,
            payment_failures=0,
            cart_value=95.0,
            viewed_shipping=True,
        ),
        customer=CustomerProfile(customer_id="c2"),
        economics=CartEconomics(cart_value=95.0, cost_basis=50.0),
        abandonment_probability=0.7,
    )
    outcome = engine.decide(context)
    assert outcome.diagnosis is Diagnosis.HIGH_SHIPPING
    assert outcome.action is RemediationAction.EXPRESS_DELIVERY_WAIVER


def test_price_shopping_with_guardrails() -> None:
    engine = CartRescueDecisionEngine()
    context = SessionContext(
        features=ClickstreamFeatures(
            time_on_page=400,
            idle_time=80,
            payment_failures=0,
            cart_value=320.0,
            viewed_shipping=False,
        ),
        customer=CustomerProfile(customer_id="c3", discount_budget_remaining=50.0),
        economics=CartEconomics(cart_value=320.0, cost_basis=200.0),
        abandonment_probability=0.72,
    )
    outcome = engine.decide(context)
    assert outcome.diagnosis is Diagnosis.PRICE_SHOPPING
    assert outcome.action is RemediationAction.TARGETED_DISCOUNT
    assert outcome.action is RemediationAction.TARGETED_DISCOUNT
