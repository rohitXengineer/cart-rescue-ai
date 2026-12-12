"""
Multi-agent decision engine for Cart Rescue AI.

Three cooperating agents analyze a checkout session, enforce commercial
guardrails, and select exactly one remediation action. Designed for direct
import into FastAPI route handlers::

    from backend.agents import CartRescueDecisionEngine, SessionContext

    engine = CartRescueDecisionEngine()
    outcome = engine.decide(session_context)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Final, Optional

from backend.ml_risk_engine import ClickstreamFeatures, MLRiskEngine

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class Diagnosis(str, Enum):
    """Root-cause label for cart abandonment behaviour."""

    PAYMENT_FAILURE = "PAYMENT_FAILURE"
    PRICE_SHOPPING = "PRICE_SHOPPING"
    HIGH_SHIPPING = "HIGH_SHIPPING"
    PASSIVE_BROWSING = "PASSIVE_BROWSING"


class RemediationAction(str, Enum):
    """Exactly one action may be emitted per decision cycle."""

    UPI_RETRY_DRAWER = "UPI_RETRY_DRAWER"
    EXPRESS_DELIVERY_WAIVER = "EXPRESS_DELIVERY_WAIVER"
    TARGETED_DISCOUNT = "TARGETED_DISCOUNT"
    DO_NOTHING = "DO_NOTHING"


# ---------------------------------------------------------------------------
# Domain dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CustomerProfile:
    """Customer eligibility and remaining promotional budget."""

    customer_id: str
    eligible: bool = True
    discount_budget_remaining: float = 100.0
    segment: str = "standard"
    consent_email: bool = True
    consent_sms: bool = True
    consent_whatsapp: bool = False
    consent_push: bool = True
    dnd_status: bool = False


@dataclass(frozen=True)
class CartEconomics:
    """Commercial context used by margin guardrails."""

    cart_value: float
    cost_basis: float

    @property
    def gross_margin_pct(self) -> float:
        if self.cart_value <= 0:
            return 0.0
        return (self.cart_value - self.cost_basis) / self.cart_value


@dataclass(frozen=True)
class SessionContext:
    """
    Full input bundle for a rescue decision.

    ``abandonment_probability`` may be pre-computed by the caller; when
    omitted the orchestrator will score the session via ``MLRiskEngine``.
    """

    features: ClickstreamFeatures
    customer: CustomerProfile
    economics: CartEconomics
    abandonment_probability: Optional[float] = None


@dataclass(frozen=True)
class OfferProposal:
    """Discount offer submitted to the margin guardrail agent."""

    discount_pct: float
    cart_value: float
    cost_basis: float
    customer: CustomerProfile


@dataclass(frozen=True)
class GuardrailConfig:
    """Configurable commercial thresholds."""

    min_profit_margin_pct: float = 0.15
    max_discount_pct: float = 0.10
    high_intent_abandonment_threshold: float = 0.30
    payment_failure_threshold: int = 1
    price_shopping_min_cart_value: float = 75.0
    price_shopping_min_time_on_page: float = 120.0
    passive_browsing_idle_ratio: float = 0.45
    default_targeted_discount_pct: float = 0.05


@dataclass(frozen=True)
class DecisionOutcome:
    """Structured response suitable for API serialization."""

    diagnosis: Diagnosis
    action: RemediationAction
    abandonment_probability: float
    confidence_score: float = 0.0
    confidence_lower: float = 0.0
    confidence_upper: float = 1.0
    diagnosis_confidence: dict[str, float] = field(default_factory=dict)
    guardrail_approved: Optional[bool] = None
    rationale: str = ""
    top_features: dict[str, Any] = field(default_factory=dict)
    incremental_margin_impact: float = 0.0
    expected_discount_cost: float = 0.0
    expected_recovery_value: float = 0.0
    self_check_passed: bool = True
    self_check_notes: list[str] = field(default_factory=list)
    cost_per_decision_usd: float = 0.001
    channel_used: str = "none"


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class AgentError(Exception):
    """Base exception for decision-engine failures."""


class InvalidSessionError(AgentError):
    """Raised when session input fails validation."""


# ---------------------------------------------------------------------------
# Diagnosis agent
# ---------------------------------------------------------------------------

_DIAGNOSIS_PRIORITY: Final[tuple[Diagnosis, ...]] = (
    Diagnosis.PAYMENT_FAILURE,
    Diagnosis.HIGH_SHIPPING,
    Diagnosis.PRICE_SHOPPING,
    Diagnosis.PASSIVE_BROWSING,
)


class DiagnosisAgent:
    """
    Rule-based analyst that maps clickstream features to a single diagnosis.

    Signals are scored independently; ties are broken using business priority
    (payment issues beat shipping concerns, and so on).
    """

    def __init__(self, config: GuardrailConfig | None = None) -> None:
        self._config = config or GuardrailConfig()

    def diagnose(self, features: ClickstreamFeatures) -> Diagnosis:
        """Return exactly one abandonment diagnosis for the session."""
        self._validate_features(features)

        scores: dict[Diagnosis, float] = {d: 0.0 for d in Diagnosis}

        if features.payment_failures >= self._config.payment_failure_threshold:
            scores[Diagnosis.PAYMENT_FAILURE] += 3.0 + features.payment_failures * 1.5
        elif features.payment_failures > 0:
            scores[Diagnosis.PAYMENT_FAILURE] += 1.5

        if features.viewed_shipping:
            scores[Diagnosis.HIGH_SHIPPING] += 2.0
            if features.idle_time > 90:
                scores[Diagnosis.HIGH_SHIPPING] += 1.0

        if (
            features.cart_value >= self._config.price_shopping_min_cart_value
            and features.time_on_page >= self._config.price_shopping_min_time_on_page
            and features.payment_failures == 0
        ):
            scores[Diagnosis.PRICE_SHOPPING] += 2.0
            if features.cart_value >= self._config.price_shopping_min_cart_value * 2:
                scores[Diagnosis.PRICE_SHOPPING] += 1.0
            if features.idle_ratio > 0.3:
                scores[Diagnosis.PRICE_SHOPPING] += 0.5

        idle_ratio = features.idle_ratio
        if idle_ratio >= self._config.passive_browsing_idle_ratio:
            scores[Diagnosis.PASSIVE_BROWSING] += 3.0
        elif idle_ratio >= self._config.passive_browsing_idle_ratio * 0.6:
            scores[Diagnosis.PASSIVE_BROWSING] += 1.0

        if features.time_on_page < 30 and features.payment_failures == 0:
            scores[Diagnosis.PASSIVE_BROWSING] += 1.5

        if features.engagement_score < 0.3:
            scores[Diagnosis.PASSIVE_BROWSING] += 1.0

        best_score = max(scores.values())
        if best_score == 0:
            diagnosis = Diagnosis.PASSIVE_BROWSING
        else:
            candidates = [d for d, s in scores.items() if s == best_score]
            diagnosis = next(d for d in _DIAGNOSIS_PRIORITY if d in candidates)

        # Compute confidence as normalized score
        total = sum(scores.values()) or 1.0
        diagnosis_confidence = {d.value: float(s / total) for d, s in scores.items()}
        self._last_confidence = diagnosis_confidence

        logger.info(
            "DiagnosisAgent: customer session diagnosed as %s (scores=%s, confidence=%.3f)",
            diagnosis.value,
            {k.value: round(v, 2) for k, v in scores.items()},
            diagnosis_confidence.get(diagnosis.value, 0.0),
        )
        return diagnosis

    def get_last_confidence(self) -> dict[str, float]:
        """Return confidence scores from the most recent diagnosis."""
        return dict(getattr(self, "_last_confidence", {}))

    @staticmethod
    def _validate_features(features: ClickstreamFeatures) -> None:
        if features.time_on_page < 0 or features.idle_time < 0:
            raise InvalidSessionError("time_on_page and idle_time must be non-negative.")
        if features.payment_failures < 0:
            raise InvalidSessionError("payment_failures must be non-negative.")
        if features.cart_value < 0:
            raise InvalidSessionError("cart_value must be non-negative.")
        if features.idle_time > features.time_on_page and features.time_on_page > 0:
            logger.warning(
                "idle_time (%.1f) exceeds time_on_page (%.1f); continuing with diagnosis.",
                features.idle_time,
                features.time_on_page,
            )


# ---------------------------------------------------------------------------
# Margin guardrail agent
# ---------------------------------------------------------------------------


class MarginGuardrailAgent:
    """
    Commercial gatekeeper for promotional offers.

    Validates minimum profit margin, remaining discount budget, and customer
    eligibility before a TARGETED_DISCOUNT may be issued.
    """

    def __init__(self, config: GuardrailConfig | None = None) -> None:
        self._config = config or GuardrailConfig()

    def is_offer_allowed(self, offer: OfferProposal) -> bool:
        """
        Return ``True`` when the proposed discount passes all guardrails.

        Checks, in order:
        1. Customer eligibility
        2. Discount percentage cap
        3. Remaining promotional budget
        4. Post-discount profit margin floor
        """
        if not offer.customer.eligible:
            logger.info(
                "MarginGuardrailAgent: customer %s is not eligible.",
                offer.customer.customer_id,
            )
            return False

        if offer.discount_pct <= 0:
            logger.warning("MarginGuardrailAgent: non-positive discount rejected.")
            return False

        if offer.discount_pct > self._config.max_discount_pct:
            logger.info(
                "MarginGuardrailAgent: discount %.1f%% exceeds cap %.1f%%.",
                offer.discount_pct * 100,
                self._config.max_discount_pct * 100,
            )
            return False

        discount_amount = offer.cart_value * offer.discount_pct
        if discount_amount > offer.customer.discount_budget_remaining:
            logger.info(
                "MarginGuardrailAgent: discount amount %.2f exceeds budget %.2f.",
                discount_amount,
                offer.customer.discount_budget_remaining,
            )
            return False

        if offer.cart_value <= 0:
            logger.info("MarginGuardrailAgent: zero cart value — offer blocked.")
            return False

        discounted_revenue = offer.cart_value * (1.0 - offer.discount_pct)
        post_discount_margin = (discounted_revenue - offer.cost_basis) / discounted_revenue

        if post_discount_margin < self._config.min_profit_margin_pct:
            logger.info(
                "MarginGuardrailAgent: post-discount margin %.1f%% below floor %.1f%%.",
                post_discount_margin * 100,
                self._config.min_profit_margin_pct * 100,
            )
            return False

        logger.info(
            "MarginGuardrailAgent: offer approved (discount=%.1f%%, margin=%.1f%%).",
            offer.discount_pct * 100,
            post_discount_margin * 100,
        )
        return True

    def has_adequate_margin(self, economics: CartEconomics) -> bool:
        """Return ``False`` when baseline cart margin is already below the floor."""
        adequate = economics.gross_margin_pct >= self._config.min_profit_margin_pct
        if not adequate:
            logger.info(
                "MarginGuardrailAgent: baseline margin %.1f%% below floor %.1f%%.",
                economics.gross_margin_pct * 100,
                self._config.min_profit_margin_pct * 100,
            )
        return adequate


# ---------------------------------------------------------------------------
# Remediation agent
# ---------------------------------------------------------------------------


class RemediationAgent:
    """
    Policy engine that maps a diagnosis to exactly one remediation action.

    Uses confidence-aware decision making and tracks action effectiveness.
    """

    def __init__(
        self,
        guardrail_agent: MarginGuardrailAgent | None = None,
        config: GuardrailConfig | None = None,
    ) -> None:
        self._config = config or GuardrailConfig()
        self._guardrails = guardrail_agent or MarginGuardrailAgent(self._config)
        self._action_history: dict[str, list[bool]] = {}

    def choose_action(
        self,
        diagnosis: Diagnosis,
        context: SessionContext,
        abandonment_probability: float,
        confidence_score: float = 0.5,
        diagnosis_confidence: dict[str, float] | None = None,
    ) -> DecisionOutcome:
        """Select exactly one remediation action for the session."""
        guardrail_approved: Optional[bool] = None

        if self._is_high_purchase_intent(context, abandonment_probability, confidence_score):
            return DecisionOutcome(
                diagnosis=diagnosis,
                action=RemediationAction.DO_NOTHING,
                abandonment_probability=abandonment_probability,
                confidence_score=confidence_score,
                diagnosis_confidence=diagnosis_confidence or {},
                guardrail_approved=None,
                rationale="High purchase intent detected; intervention withheld.",
                top_features={},
            )

        if not self._guardrails.has_adequate_margin(context.economics):
            return DecisionOutcome(
                diagnosis=diagnosis,
                action=RemediationAction.DO_NOTHING,
                abandonment_probability=abandonment_probability,
                confidence_score=confidence_score,
                diagnosis_confidence=diagnosis_confidence or {},
                guardrail_approved=False,
                rationale="Cart margin below minimum threshold; offer blocked.",
                top_features={},
            )

        action, rationale, guardrail_approved, top_features = self._map_diagnosis_to_action(
            diagnosis, context, abandonment_probability, confidence_score
        )

        logger.info(
            "RemediationAgent: diagnosis=%s action=%s probability=%.3f confidence=%.3f",
            diagnosis.value,
            action.value,
            abandonment_probability,
            confidence_score,
        )

        return DecisionOutcome(
            diagnosis=diagnosis,
            action=action,
            abandonment_probability=abandonment_probability,
            confidence_score=confidence_score,
            diagnosis_confidence=diagnosis_confidence or {},
            guardrail_approved=guardrail_approved,
            rationale=rationale,
            top_features=top_features or {},
        )

    def record_outcome(self, action: str, converted: bool) -> None:
        """Track action effectiveness for learning."""
        if action not in self._action_history:
            self._action_history[action] = []
        self._action_history[action].append(converted)

    def get_action_success_rate(self, action: str) -> float:
        """Get historical success rate for an action."""
        history = self._action_history.get(action, [])
        if not history:
            return 0.0
        return sum(history) / len(history)

    def _map_diagnosis_to_action(
        self,
        diagnosis: Diagnosis,
        context: SessionContext,
        abandonment_probability: float,
        confidence_score: float,
    ) -> tuple[RemediationAction, str, Optional[bool], dict[str, Any]]:
        if diagnosis is Diagnosis.PAYMENT_FAILURE:
            return (
                RemediationAction.UPI_RETRY_DRAWER,
                "Payment failures detected; surfacing UPI retry drawer.",
                None,
                {"trigger": "payment_failures", "count": context.features.payment_failures},
            )

        if diagnosis is Diagnosis.HIGH_SHIPPING:
            return (
                RemediationAction.EXPRESS_DELIVERY_WAIVER,
                "Shipping-page friction detected; offering express delivery waiver.",
                None,
                {"trigger": "shipping_friction", "score": context.features.shipping_friction},
            )

        if diagnosis is Diagnosis.PRICE_SHOPPING:
            # Dynamic discount based on confidence and cart value
            discount_pct = self._compute_dynamic_discount(
                context, abandonment_probability, confidence_score
            )
            offer = OfferProposal(
                discount_pct=discount_pct,
                cart_value=context.economics.cart_value,
                cost_basis=context.economics.cost_basis,
                customer=context.customer,
            )
            approved = self._guardrails.is_offer_allowed(offer)
            if approved:
                return (
                    RemediationAction.TARGETED_DISCOUNT,
                    f"Price-shopping behaviour with {discount_pct*100:.0f}%% guardrail-approved discount.",
                    True,
                    {"discount_pct": discount_pct, "cart_value": context.economics.cart_value},
                )
            return (
                RemediationAction.DO_NOTHING,
                "Price-shopping detected but discount blocked by guardrails.",
                False,
                {"reason": "guardrail_blocked"},
            )

        return (
            RemediationAction.DO_NOTHING,
            "Passive browsing; no high-value intervention warranted.",
            None,
            {"reason": "low_intent"},
        )

    def _compute_dynamic_discount(
        self,
        context: SessionContext,
        abandonment_probability: float,
        confidence_score: float,
    ) -> float:
        """Compute personalized discount based on risk, confidence, and margin."""
        base_discount = self._config.default_targeted_discount_pct

        # Scale discount with abandonment probability (capped)
        risk_factor = min(abandonment_probability / 0.8, 1.0)
        discount = base_discount * (0.5 + 0.5 * risk_factor)

        # Reduce discount for high-confidence predictions (less desperation)
        if confidence_score > 0.7:
            discount *= 0.9

        # Ensure post-discount margin is viable
        max_discount = max(0.0, 1.0 - self._config.min_profit_margin_pct - 0.05)
        return min(discount, max_discount, self._config.max_discount_pct)

    def _is_high_purchase_intent(
        self,
        context: SessionContext,
        abandonment_probability: float,
        confidence_score: float,
    ) -> bool:
        """Shoppers likely to convert without an incentive."""
        features = context.features

        ml_signal = abandonment_probability <= self._config.high_intent_abandonment_threshold
        behavioural_signal = (
            features.payment_failures == 0
            and features.viewed_shipping
            and features.idle_ratio < 0.25
            and features.time_on_page >= 60
        )
        high_engagement = features.engagement_score > 0.7

        return (ml_signal or behavioural_signal) and high_engagement


# ---------------------------------------------------------------------------
# Orchestrator (FastAPI-friendly entry point)
# ---------------------------------------------------------------------------


class CartRescueDecisionEngine:
    """
    Facade that wires all three agents into a single ``decide`` call.

    Instantiate once at application startup and reuse across requests::

        engine = CartRescueDecisionEngine()

        @app.post("/rescue/decide")
        def decide(context: SessionContext) -> DecisionOutcome:
            return engine.decide(context)
    """

    def __init__(
        self,
        config: GuardrailConfig | None = None,
        risk_engine: MLRiskEngine | None = None,
    ) -> None:
        self._config = config or GuardrailConfig()
        self._diagnosis_agent = DiagnosisAgent(self._config)
        self._guardrail_agent = MarginGuardrailAgent(self._config)
        self._remediation_agent = RemediationAgent(self._guardrail_agent, self._config)
        self._risk_engine = risk_engine or MLRiskEngine()

    @property
    def diagnosis_agent(self) -> DiagnosisAgent:
        return self._diagnosis_agent

    @property
    def guardrail_agent(self) -> MarginGuardrailAgent:
        return self._guardrail_agent

    @property
    def remediation_agent(self) -> RemediationAgent:
        return self._remediation_agent

    def decide(self, context: SessionContext) -> DecisionOutcome:
        """
        Run the full multi-agent pipeline and return a structured outcome.

        Steps:
        1. Score abandonment probability (ML) with confidence
        2. Diagnose root cause with confidence scores
        3. Select remediation action under guardrails
        4. Self-check: validate decision against business goals
        """
        try:
            ml_result = self._resolve_abandonment_probability(context)
            if isinstance(ml_result, dict):
                abandonment_probability = ml_result["probability"]
                confidence_score = ml_result.get("confidence_score", 0.5)
                top_features = ml_result.get("top_features", {})
            else:
                abandonment_probability = ml_result
                confidence_score = 0.5
                top_features = {}

            diagnosis = self._diagnosis_agent.diagnose(context.features)
            diagnosis_confidence = self._diagnosis_agent.get_last_confidence()

            outcome = self._remediation_agent.choose_action(
                diagnosis=diagnosis,
                context=context,
                abandonment_probability=abandonment_probability,
                confidence_score=confidence_score,
                diagnosis_confidence=diagnosis_confidence,
            )

            # Compute incremental margin impact and cost
            incremental_margin, expected_discount, expected_recovery = self._compute_economics(
                outcome, context
            )

            # Self-check validation
            self_check_passed, self_check_notes = self._self_check(
                outcome, context, incremental_margin, confidence_score
            )

            # Determine channel based on consent
            channel = self._select_channel(outcome, context)

            # Enrich with ML details and business metrics
            outcome_dict = {
                "diagnosis": outcome.diagnosis,
                "action": outcome.action,
                "abandonment_probability": outcome.abandonment_probability,
                "confidence_score": confidence_score,
                "diagnosis_confidence": diagnosis_confidence,
                "guardrail_approved": outcome.guardrail_approved,
                "rationale": outcome.rationale,
                "top_features": top_features,
                "incremental_margin_impact": incremental_margin,
                "expected_discount_cost": expected_discount,
                "expected_recovery_value": expected_recovery,
                "self_check_passed": self_check_passed,
                "self_check_notes": self_check_notes,
                "cost_per_decision_usd": 0.001,
                "channel_used": channel,
            }
            logger.info(
                "CartRescueDecisionEngine: decision=%s action=%s prob=%.3f conf=%.3f margin=%.2f check=%s",
                outcome.diagnosis.value,
                outcome.action.value,
                abandonment_probability,
                confidence_score,
                incremental_margin,
                "PASS" if self_check_passed else "FAIL",
            )
            return DecisionOutcome(**outcome_dict)
        except InvalidSessionError:
            raise
        except Exception as exc:
            raise AgentError(f"Decision pipeline failed: {exc}") from exc

    def _compute_economics(
        self, outcome: DecisionOutcome, context: SessionContext
    ) -> tuple[float, float, float]:
        """Compute expected incremental margin, discount cost, and recovery value."""
        cart_value = context.economics.cart_value
        cost_basis = context.economics.cost_basis
        baseline_margin = cart_value - cost_basis

        if outcome.action == RemediationAction.TARGETED_DISCOUNT:
            discount_pct = 0.05
            discount_amount = cart_value * discount_pct
            discounted_revenue = cart_value - discount_amount
            post_margin = discounted_revenue - cost_basis
            incremental_margin = post_margin - baseline_margin
            return incremental_margin, discount_amount, discounted_revenue

        if outcome.action == RemediationAction.EXPRESS_DELIVERY_WAIVER:
            shipping_cost = 50.0
            incremental_margin = -shipping_cost
            return incremental_margin, shipping_cost, cart_value

        if outcome.action == RemediationAction.UPI_RETRY_DRAWER:
            return 0.0, 0.0, cart_value

        return 0.0, 0.0, 0.0

    def _self_check(
        self, outcome: DecisionOutcome, context: SessionContext, incremental_margin: float, confidence: float
    ) -> tuple[bool, list[str]]:
        """
        Validate the decision against business goals before finalizing.

        Checks:
        1. Action matches diagnosis
        2. Discount is justified by risk score
        3. Incremental margin is non-negative for discount actions
        4. High-confidence high-risk sessions get intervention
        5. Low-risk sessions get do_nothing
        """
        notes: list[str] = []
        passed = True

        # Check 1: Action-diagnosis alignment
        expected_actions = {
            Diagnosis.PAYMENT_FAILURE: RemediationAction.UPI_RETRY_DRAWER,
            Diagnosis.HIGH_SHIPPING: RemediationAction.EXPRESS_DELIVERY_WAIVER,
            Diagnosis.PRICE_SHOPPING: RemediationAction.TARGETED_DISCOUNT,
            Diagnosis.PASSIVE_BROWSING: RemediationAction.DO_NOTHING,
        }
        if expected_actions.get(outcome.diagnosis) != outcome.action and outcome.action != RemediationAction.DO_NOTHING:
            notes.append(f"Action mismatch: {outcome.diagnosis.value} should map to {expected_actions.get(outcome.diagnosis, 'DO_NOTHING').value}, got {outcome.action.value}")
            passed = False

        # Check 2: High risk + high confidence should have intervention
        if outcome.abandonment_probability > 0.7 and confidence > 0.7 and outcome.action == RemediationAction.DO_NOTHING:
            notes.append("High risk/high confidence session with no intervention")
            passed = False

        # Check 3: Low risk should not get expensive intervention
        if outcome.abandonment_probability < 0.3 and outcome.action == RemediationAction.TARGETED_DISCOUNT:
            notes.append("Low risk session received discount intervention")
            passed = False

        # Check 4: Discount actions should have positive incremental margin
        if outcome.action == RemediationAction.TARGETED_DISCOUNT and incremental_margin < 0:
            notes.append(f"Discount action has negative incremental margin: {incremental_margin:.2f}")
            passed = False

        # Check 5: Guardrail approval for discount
        if outcome.action == RemediationAction.TARGETED_DISCOUNT and not outcome.guardrail_approved:
            notes.append("Discount action without guardrail approval")
            passed = False

        if not passed:
            logger.warning("Self-check failed: %s", notes)
        else:
            logger.debug("Self-check passed for session")

        return passed, notes

    def _select_channel(self, outcome: DecisionOutcome, context: SessionContext) -> str:
        """Select notification channel based on action and user consent."""
        customer = context.customer

        if outcome.action == RemediationAction.DO_NOTHING:
            return "none"

        if outcome.action == RemediationAction.UPI_RETRY_DRAWER:
            if customer.consent_push:
                return "push"
            if customer.consent_sms and not customer.dnd_status:
                return "sms"
            return "in_app"

        if outcome.action == RemediationAction.EXPRESS_DELIVERY_WAIVER:
            if customer.consent_email:
                return "email"
            if customer.consent_whatsapp:
                return "whatsapp"
            return "in_app"

        if outcome.action == RemediationAction.TARGETED_DISCOUNT:
            if customer.consent_email:
                return "email"
            if customer.consent_whatsapp:
                return "whatsapp"
            if customer.consent_sms and not customer.dnd_status:
                return "sms"
            return "in_app"

        return "in_app"

    def _resolve_abandonment_probability(self, context: SessionContext) -> float | dict[str, Any]:
        if context.abandonment_probability is not None:
            prob = context.abandonment_probability
            return {
                "probability": prob,
                "confidence_score": 0.5,
                "top_features": {},
            }
        return self._risk_engine.predict_with_confidence(context.features)


# ---------------------------------------------------------------------------
# Module smoke test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")

    engine = CartRescueDecisionEngine()

    scenarios: list[tuple[str, SessionContext]] = [
        (
            "payment failure",
            SessionContext(
                features=ClickstreamFeatures(
                    time_on_page=240,
                    idle_time=60,
                    payment_failures=3,
                    cart_value=150.0,
                    viewed_shipping=True,
                ),
                customer=CustomerProfile(customer_id="cust-001"),
                economics=CartEconomics(cart_value=150.0, cost_basis=90.0),
            ),
        ),
        (
            "price shopping (guardrail-approved discount)",
            SessionContext(
                features=ClickstreamFeatures(
                    time_on_page=400,
                    idle_time=80,
                    payment_failures=0,
                    cart_value=320.0,
                    viewed_shipping=False,
                ),
                customer=CustomerProfile(customer_id="cust-002", discount_budget_remaining=50.0),
                economics=CartEconomics(cart_value=320.0, cost_basis=200.0),
                abandonment_probability=0.72,
            ),
        ),
        (
            "high shipping",
            SessionContext(
                features=ClickstreamFeatures(
                    time_on_page=180,
                    idle_time=120,
                    payment_failures=0,
                    cart_value=95.0,
                    viewed_shipping=True,
                ),
                customer=CustomerProfile(customer_id="cust-003"),
                economics=CartEconomics(cart_value=95.0, cost_basis=50.0),
                abandonment_probability=0.68,
            ),
        ),
    ]

    for label, session in scenarios:
        result = engine.decide(session)
        print(
            f"[{label}] diagnosis={result.diagnosis.value} "
            f"action={result.action.value} "
            f"p(abandon)={result.abandonment_probability:.3f} "
            f"— {result.rationale}"
        )
