"""
SQLite or PostgreSQL audit trail for Cart Rescue AI decisions.

Records every rescue decision, supports conversion updates, and exposes
aggregate metrics for dashboard and holdout analysis.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import math
import os
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from backend import postgres
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final, Generator, Optional

logger = logging.getLogger(__name__)

DEFAULT_DB_FILENAME: Final[str] = "cart_rescue_audit.db"

_SCHEMA_SQL: Final[str] = """
CREATE TABLE IF NOT EXISTS rescue_sessions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id          TEXT    NOT NULL UNIQUE,
    timestamp           TEXT    NOT NULL,
    risk_score          REAL    NOT NULL,
    diagnosis           TEXT    NOT NULL,
    selected_action     TEXT    NOT NULL,
    is_holdout_control  INTEGER NOT NULL DEFAULT 0,
    converted           INTEGER NOT NULL DEFAULT 0,
    margin_impact       REAL    NOT NULL DEFAULT 0.0,
    decision_latency_ms REAL    NOT NULL,
    cart_value          REAL    NOT NULL DEFAULT 0.0,
    self_check_passed   INTEGER NOT NULL DEFAULT 1,
    incremental_margin  REAL    NOT NULL DEFAULT 0.0,
    discount_cost       REAL    NOT NULL DEFAULT 0.0,
    recovery_value      REAL    NOT NULL DEFAULT 0.0,
    channel_used        TEXT    NOT NULL DEFAULT 'none',
    consent_compliant   INTEGER NOT NULL DEFAULT 1,
    confidence_score    REAL    NOT NULL DEFAULT 0.5,
    top_features        TEXT    NOT NULL DEFAULT '{}',
    session_timeline    TEXT    NOT NULL DEFAULT '[]'
);

CREATE INDEX IF NOT EXISTS idx_rescue_sessions_timestamp
    ON rescue_sessions (timestamp);

CREATE INDEX IF NOT EXISTS idx_rescue_sessions_holdout
    ON rescue_sessions (is_holdout_control);

CREATE INDEX IF NOT EXISTS idx_rescue_sessions_converted
    ON rescue_sessions (converted);

CREATE INDEX IF NOT EXISTS idx_rescue_sessions_action
    ON rescue_sessions (selected_action);
"""


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SessionAuditRecord:
    """Input payload for ``log_session``."""

    session_id: str
    risk_score: float
    diagnosis: str
    selected_action: str
    decision_latency_ms: float
    is_holdout_control: bool = False
    converted: bool = False
    margin_impact: float = 0.0
    timestamp: Optional[datetime] = None
    cart_value: float = 0.0
    self_check_passed: bool = True
    incremental_margin: float = 0.0
    discount_cost: float = 0.0
    recovery_value: float = 0.0
    channel_used: str = "none"
    consent_compliant: bool = True
    confidence_score: float = 0.5
    top_features: dict[str, Any] = field(default_factory=dict)
    session_timeline: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class AnalyticsSummary:
    """Aggregate metrics exposed by ``GET /api/analytics``."""

    total_sessions: int
    recovered_carts: int
    recovered_revenue: float
    saved_margin: float
    holdout_margin_lift: float
    average_latency: float
    self_check_pass_rate: float = 1.0
    consent_compliance_rate: float = 1.0
    incremental_margin_saved: float = 0.0
    avg_discount_per_recovery: float = 0.0


@dataclass(frozen=True)
class DashboardMetrics:
    """Aggregate KPIs for the rescue dashboard."""

    total_sessions: int
    converted_sessions: int
    conversion_rate: float
    avg_risk_score: float
    avg_decision_latency_ms: float
    holdout_sessions: int
    treatment_sessions: int
    action_breakdown: dict[str, int]
    diagnosis_breakdown: dict[str, int]
    self_check_pass_rate: float = 1.0
    consent_compliance_rate: float = 1.0
    incremental_margin_saved: float = 0.0
    avg_discount_per_intervention: float = 0.0


@dataclass(frozen=True)
class HoldoutMarginLift:
    """Comparison of margin impact between treatment and holdout cohorts."""

    treatment_avg_margin: float
    control_avg_margin: float
    margin_lift: float
    treatment_sessions: int
    control_sessions: int
    treatment_converted: int
    control_converted: int
    treatment_conversion_rate: float
    control_conversion_rate: float
    p_value: float = 1.0
    is_significant: bool = False


class AuditLoggerError(Exception):
    """Raised when audit persistence or querying fails."""


# ---------------------------------------------------------------------------
# Logger
# ---------------------------------------------------------------------------


class AuditLogger:
    """
    Persistent audit store for rescue decisions.

    Safe for FastAPI — each public method opens and closes its own connection::

        audit = AuditLogger()
        audit.log_session(record)
        metrics = audit.get_dashboard_metrics()
    """

    def __init__(self, db_path: Path | str | None = None) -> None:
        self._url = os.getenv("CART_DATABASE_URL")
        self._db_path = (
            Path(db_path)
            if db_path is not None
            else Path(__file__).resolve().parent / DEFAULT_DB_FILENAME
        )
        self._initialize_database()

    @property
    def db_path(self) -> Path:
        return self._db_path

    # ------------------------------------------------------------------
    # Write paths
    # ------------------------------------------------------------------

    def claim_notification(self, session_id: str, channel: str) -> bool:
        """Reserve one attempt per session, including across worker processes."""
        with self._connection() as conn:
            return conn.execute(
                "INSERT INTO notification_claims VALUES (?, ?) ON CONFLICT DO NOTHING",
                (session_id, channel),
            ).rowcount == 1

    def log_session(self, record: SessionAuditRecord) -> None:
        """
        Persist a rescue decision. Upserts on ``session_id``.

        Raises ``AuditLoggerError`` on validation or database failures.
        """
        self._validate_record(record)
        ts = (record.timestamp or datetime.now(timezone.utc)).isoformat()

        sql = """
            INSERT INTO rescue_sessions (
                session_id, timestamp, risk_score, diagnosis, selected_action,
                is_holdout_control, converted, margin_impact, decision_latency_ms,
                cart_value, self_check_passed, incremental_margin, discount_cost,
                recovery_value, channel_used, consent_compliant, confidence_score,
                top_features, session_timeline
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                timestamp           = excluded.timestamp,
                risk_score          = excluded.risk_score,
                diagnosis           = excluded.diagnosis,
                selected_action     = excluded.selected_action,
                is_holdout_control  = excluded.is_holdout_control,
                decision_latency_ms = excluded.decision_latency_ms,
                cart_value          = excluded.cart_value,
                self_check_passed   = excluded.self_check_passed,
                incremental_margin  = excluded.incremental_margin,
                discount_cost       = excluded.discount_cost,
                recovery_value      = excluded.recovery_value,
                channel_used        = excluded.channel_used,
                consent_compliant   = excluded.consent_compliant,
                confidence_score    = excluded.confidence_score,
                top_features        = excluded.top_features,
                session_timeline    = excluded.session_timeline
        """
        params = (
            record.session_id,
            ts,
            record.risk_score,
            record.diagnosis,
            record.selected_action,
            int(record.is_holdout_control),
            int(record.converted),
            record.margin_impact,
            record.decision_latency_ms,
            record.cart_value,
            int(record.self_check_passed),
            record.incremental_margin,
            record.discount_cost,
            record.recovery_value,
            record.channel_used,
            int(record.consent_compliant),
            float(record.confidence_score),
            json.dumps(record.top_features),
            json.dumps(record.session_timeline),
        )

        try:
            with self._connection() as conn:
                conn.execute(sql, params)
            logger.info("Logged session %s (action=%s)", record.session_id, record.selected_action)
        except sqlite3.Error as exc:
            raise AuditLoggerError(f"Failed to log session {record.session_id}: {exc}") from exc

    def update_conversion(
        self,
        session_id: str,
        converted: bool,
        margin_impact: float = 0.0,
    ) -> None:
        """
        Update conversion status and margin impact for an existing session.

        Raises ``AuditLoggerError`` when the session is not found.
        """
        if not session_id or not session_id.strip():
            raise AuditLoggerError("session_id is required.")

        sql = """
            UPDATE rescue_sessions
            SET converted = ?, margin_impact = ?
            WHERE session_id = ?
        """
        params = (int(converted), margin_impact, session_id)

        try:
            with self._connection() as conn:
                cursor = conn.execute(sql, params)
                if cursor.rowcount == 0:
                    raise AuditLoggerError(f"Session not found: {session_id}")
            logger.info(
                "Updated conversion for %s: converted=%s margin_impact=%.2f",
                session_id,
                converted,
                margin_impact,
            )
        except AuditLoggerError:
            raise
        except sqlite3.Error as exc:
            raise AuditLoggerError(
                f"Failed to update conversion for {session_id}: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # Read paths
    # ------------------------------------------------------------------

    def get_dashboard_metrics(self) -> DashboardMetrics:
        """Return aggregate KPIs across all logged sessions."""
        try:
            with self._connection() as conn:
                summary = conn.execute(
                    """
                    SELECT
                        COUNT(*)                                        AS total_sessions,
                        COALESCE(SUM(converted), 0)                     AS converted_sessions,
                        COALESCE(AVG(risk_score), 0.0)                  AS avg_risk_score,
                        COALESCE(AVG(decision_latency_ms), 0.0)         AS avg_decision_latency_ms,
                        COALESCE(SUM(is_holdout_control), 0)             AS holdout_sessions
                    FROM rescue_sessions
                    """
                ).fetchone()

                action_rows = conn.execute(
                    """
                    SELECT selected_action, COUNT(*) AS cnt
                    FROM rescue_sessions
                    GROUP BY selected_action
                    """
                ).fetchall()

                diagnosis_rows = conn.execute(
                    """
                    SELECT diagnosis, COUNT(*) AS cnt
                    FROM rescue_sessions
                    GROUP BY diagnosis
                    """
                ).fetchall()

                validation = conn.execute(
                    """
                    SELECT
                        COALESCE(AVG(CAST(self_check_passed AS FLOAT)), 1.0) AS self_check_pass_rate,
                        COALESCE(AVG(CAST(consent_compliant AS FLOAT)), 1.0) AS consent_compliance_rate,
                        COALESCE(SUM(incremental_margin), 0.0) AS incremental_margin_saved,
                        COALESCE(AVG(CASE WHEN selected_action != 'DO_NOTHING' THEN discount_cost ELSE NULL END), 0.0) AS avg_discount_per_intervention
                    FROM rescue_sessions
                    """
                ).fetchone()

            total = int(summary["total_sessions"])
            converted = int(summary["converted_sessions"])
            holdout = int(summary["holdout_sessions"])

            return DashboardMetrics(
                total_sessions=total,
                converted_sessions=converted,
                conversion_rate=(converted / total) if total else 0.0,
                avg_risk_score=float(summary["avg_risk_score"]),
                avg_decision_latency_ms=float(summary["avg_decision_latency_ms"]),
                holdout_sessions=holdout,
                treatment_sessions=total - holdout,
                action_breakdown={row["selected_action"]: int(row["cnt"]) for row in action_rows},
                diagnosis_breakdown={row["diagnosis"]: int(row["cnt"]) for row in diagnosis_rows},
                self_check_pass_rate=float(validation["self_check_pass_rate"]),
                consent_compliance_rate=float(validation["consent_compliance_rate"]),
                incremental_margin_saved=float(validation["incremental_margin_saved"]),
                avg_discount_per_intervention=float(validation["avg_discount_per_intervention"]),
            )
        except sqlite3.Error as exc:
            raise AuditLoggerError(f"Failed to compute dashboard metrics: {exc}") from exc

    def compute_holdout_margin_lift(self) -> HoldoutMarginLift:
        """
        Compare average margin impact and conversion between treatment and holdout.

        ``margin_lift`` = treatment avg margin − control avg margin.
        """
        try:
            with self._connection() as conn:
                treatment = conn.execute(
                    """
                    SELECT
                        COUNT(*)                            AS sessions,
                        COALESCE(SUM(converted), 0)         AS converted,
                        COALESCE(AVG(margin_impact), 0.0)   AS avg_margin
                    FROM rescue_sessions
                    WHERE is_holdout_control = 0
                    """
                ).fetchone()

                control = conn.execute(
                    """
                    SELECT
                        COUNT(*)                            AS sessions,
                        COALESCE(SUM(converted), 0)         AS converted,
                        COALESCE(AVG(margin_impact), 0.0)   AS avg_margin
                    FROM rescue_sessions
                    WHERE is_holdout_control = 1
                    """
                ).fetchone()

            treatment_sessions = int(treatment["sessions"])
            control_sessions = int(control["sessions"])
            treatment_converted = int(treatment["converted"])
            control_converted = int(control["converted"])

            treatment_avg = float(treatment["avg_margin"])
            control_avg = float(control["avg_margin"])

            p_value = self._compute_conversion_p_value(
                treatment_converted, treatment_sessions,
                control_converted, control_sessions,
            )

            return HoldoutMarginLift(
                treatment_avg_margin=treatment_avg,
                control_avg_margin=control_avg,
                margin_lift=treatment_avg - control_avg,
                treatment_sessions=treatment_sessions,
                control_sessions=control_sessions,
                treatment_converted=treatment_converted,
                control_converted=control_converted,
                treatment_conversion_rate=(
                    treatment_converted / treatment_sessions if treatment_sessions else 0.0
                ),
                control_conversion_rate=(
                    control_converted / control_sessions if control_sessions else 0.0
                ),
                p_value=p_value,
                is_significant=p_value < 0.05,
            )
        except sqlite3.Error as exc:
            raise AuditLoggerError(f"Failed to compute holdout margin lift: {exc}") from exc

    @staticmethod
    def _compute_conversion_p_value(
        treatment_converted: int, treatment_total: int,
        control_converted: int, control_total: int,
    ) -> float:
        """
        Compute two-proportion z-test p-value for treatment vs control conversion.

        Returns 1.0 when sample sizes are too small for a meaningful test.
        """
        if treatment_total == 0 or control_total == 0:
            return 1.0

        p1 = treatment_converted / treatment_total
        p2 = control_converted / control_total
        p_pool = (treatment_converted + control_converted) / (treatment_total + control_total)

        if p_pool == 0 or p_pool == 1:
            return 1.0

        se = (p_pool * (1 - p_pool) * (1 / treatment_total + 1 / control_total)) ** 0.5
        if se == 0:
            return 1.0

        z = (p1 - p2) / se
        return math.erfc(abs(z) / math.sqrt(2))

    def get_analytics(self) -> AnalyticsSummary:
        """Return dashboard analytics for the FastAPI ``/api/analytics`` endpoint."""
        try:
            with self._connection() as conn:
                row = conn.execute(
                    """
                    SELECT
                        COUNT(*)                                                    AS total_sessions,
                        COALESCE(AVG(decision_latency_ms), 0.0)                   AS average_latency,
                        COALESCE(SUM(CASE
                            WHEN converted = 1
                             AND selected_action != 'DO_NOTHING'
                             AND is_holdout_control = 0
                            THEN 1 ELSE 0 END), 0)                                  AS recovered_carts,
                        COALESCE(SUM(CASE
                            WHEN converted = 1
                             AND selected_action != 'DO_NOTHING'
                             AND is_holdout_control = 0
                            THEN cart_value ELSE 0 END), 0.0)                       AS recovered_revenue,
                        COALESCE(SUM(CASE
                            WHEN converted = 1 AND margin_impact > 0
                            THEN margin_impact ELSE 0 END), 0.0)                    AS saved_margin
                    FROM rescue_sessions
                    """
                ).fetchone()

            holdout = self.compute_holdout_margin_lift()

            dashboard = self.get_dashboard_metrics()

            return AnalyticsSummary(
                total_sessions=int(row["total_sessions"]),
                recovered_carts=int(row["recovered_carts"]),
                recovered_revenue=float(row["recovered_revenue"]),
                saved_margin=float(row["saved_margin"]),
                holdout_margin_lift=holdout.margin_lift,
                average_latency=float(row["average_latency"]),
                self_check_pass_rate=dashboard.self_check_pass_rate,
                consent_compliance_rate=dashboard.consent_compliance_rate,
                incremental_margin_saved=dashboard.incremental_margin_saved,
                avg_discount_per_recovery=dashboard.avg_discount_per_intervention,
            )
        except sqlite3.Error as exc:
            raise AuditLoggerError(f"Failed to compute analytics: {exc}") from exc

    def get_session_timeline(self, session_id: str) -> dict[str, Any]:
        """Return full timeline and explainability data for a session."""
        try:
            with self._connection() as conn:
                row = conn.execute(
                    """
                    SELECT session_id, timestamp, risk_score, diagnosis, selected_action,
                           decision_latency_ms, is_holdout_control, converted, margin_impact,
                           cart_value, self_check_passed, incremental_margin, discount_cost,
                           recovery_value, channel_used, consent_compliant, confidence_score,
                           top_features, session_timeline
                    FROM rescue_sessions
                    WHERE session_id = ?
                    """,
                    (session_id,),
                ).fetchone()

            if not row:
                raise AuditLoggerError(f"Session not found: {session_id}")

            return {
                "session_id": row["session_id"],
                "timestamp": row["timestamp"],
                "risk_score": float(row["risk_score"]),
                "diagnosis": row["diagnosis"],
                "selected_action": row["selected_action"],
                "decision_latency_ms": float(row["decision_latency_ms"]),
                "is_holdout_control": bool(row["is_holdout_control"]),
                "converted": bool(row["converted"]),
                "margin_impact": float(row["margin_impact"]),
                "cart_value": float(row["cart_value"]),
                "self_check_passed": bool(row["self_check_passed"]),
                "incremental_margin": float(row["incremental_margin"]),
                "discount_cost": float(row["discount_cost"]),
                "recovery_value": float(row["recovery_value"]),
                "channel_used": row["channel_used"],
                "consent_compliant": bool(row["consent_compliant"]),
                "confidence_score": float(row["confidence_score"]),
                "top_features": json.loads(row["top_features"] or "{}"),
                "session_timeline": json.loads(row["session_timeline"] or "[]"),
            }
        except AuditLoggerError:
            raise
        except sqlite3.Error as exc:
            raise AuditLoggerError(f"Failed to load session timeline: {exc}") from exc

    def get_business_insights(self) -> dict[str, Any]:
        """Return actionable business insights from audit data."""
        try:
            with self._connection() as conn:
                # Diagnosis breakdown with conversion rates
                diagnosis_rows = conn.execute(
                    """
                    SELECT diagnosis, COUNT(*) AS total,
                           SUM(converted) AS converted,
                           AVG(risk_score) AS avg_risk
                    FROM rescue_sessions
                    GROUP BY diagnosis
                    ORDER BY total DESC
                    """
                ).fetchall()

                # Action effectiveness
                action_rows = conn.execute(
                    """
                    SELECT selected_action, COUNT(*) AS total,
                           SUM(converted) AS recovered,
                           AVG(discount_cost) AS avg_discount
                    FROM rescue_sessions
                    WHERE selected_action != 'DO_NOTHING'
                    GROUP BY selected_action
                    ORDER BY recovered DESC
                    """
                ).fetchall()

                # Recent trend (last 7 days)
                trend_row = conn.execute(
                    """
                    SELECT COUNT(*) AS recent_sessions,
                           SUM(CASE WHEN converted = 1 AND selected_action != 'DO_NOTHING' THEN 1 ELSE 0 END) AS recent_recovered,
                           SUM(CASE WHEN converted = 1 AND selected_action != 'DO_NOTHING' THEN cart_value ELSE 0 END) AS recent_revenue
                    FROM rescue_sessions
                    WHERE timestamp >= datetime('now', '-7 days')
                    """
                ).fetchone()

                # Payment failure trend
                payment_trend = conn.execute(
                    """
                    SELECT COUNT(*) AS payment_failures,
                           SUM(CASE WHEN selected_action = 'UPI_RETRY_DRAWER' AND converted = 1 THEN 1 ELSE 0 END) AS recovered
                    FROM rescue_sessions
                    WHERE diagnosis = 'PAYMENT_FAILURE'
                    AND timestamp >= datetime('now', '-7 days')
                    """
                ).fetchone()

                # Shipping trend
                shipping_trend = conn.execute(
                    """
                    SELECT COUNT(*) AS shipping_issues,
                           SUM(CASE WHEN selected_action = 'EXPRESS_DELIVERY_WAIVER' AND converted = 1 THEN 1 ELSE 0 END) AS recovered
                    FROM rescue_sessions
                    WHERE diagnosis = 'HIGH_SHIPPING'
                    AND timestamp >= datetime('now', '-7 days')
                    """
                ).fetchone()

            recent_sessions = int(trend_row["recent_sessions"] or 0) if trend_row else 0
            recent_recovered = int(trend_row["recent_recovered"] or 0) if trend_row else 0
            recent_revenue = float(trend_row["recent_revenue"] or 0) if trend_row else 0.0

            payment_failures = int(payment_trend["payment_failures"] or 0) if payment_trend else 0
            payment_recovered = int(payment_trend["recovered"] or 0) if payment_trend else 0

            shipping_issues = int(shipping_trend["shipping_issues"] or 0) if shipping_trend else 0
            shipping_recovered = int(shipping_trend["recovered"] or 0) if shipping_trend else 0

            insights = []
            if payment_failures > 0:
                recovery_rate = (payment_recovered / payment_failures * 100) if payment_failures > 0 else 0
                insights.append({
                    "type": "payment_failures",
                    "title": "Payment failures increased",
                    "description": f"{payment_failures} payment failures in last 7 days. Retry UPI recovered {recovery_rate:.0f}% of them.",
                    "severity": "high" if recovery_rate < 50 else "medium",
                })

            if shipping_issues > 0:
                recovery_rate = (shipping_recovered / shipping_issues * 100) if shipping_issues > 0 else 0
                insights.append({
                    "type": "shipping",
                    "title": "Shipping cost causing abandonment",
                    "description": f"{shipping_issues} sessions abandoned due to shipping. Free shipping waiver recovered {recovery_rate:.0f}%.",
                    "severity": "high" if recovery_rate < 50 else "medium",
                })

            if recent_sessions > 0:
                insights.append({
                    "type": "revenue",
                    "title": "AI saved revenue today",
                    "description": f"AI recovered {recent_recovered} orders worth ₹{recent_revenue:,.0f} in the last 7 days.",
                    "severity": "success",
                })

            # Best performing action
            if action_rows:
                best_action = max(action_rows, key=lambda x: x["recovered"] or 0)
                insights.append({
                    "type": "best_action",
                    "title": "Best performing intervention",
                    "description": f"{best_action['selected_action']} recovered {best_action['recovered']} out of {best_action['total']} sessions.",
                    "severity": "success",
                })

            return {
                "insights": insights,
                "diagnosis_breakdown": [
                    {
                        "diagnosis": row["diagnosis"],
                        "total": int(row["total"]),
                        "converted": int(row["converted"]),
                        "avg_risk": float(row["avg_risk"]),
                    }
                    for row in diagnosis_rows
                ],
                "action_effectiveness": [
                    {
                        "action": row["selected_action"],
                        "total": int(row["total"]),
                        "recovered": int(row["recovered"]),
                        "avg_discount": float(row["avg_discount"]),
                    }
                    for row in action_rows
                ],
                "recent_7d": {
                    "sessions": recent_sessions,
                    "recovered": recent_recovered,
                    "revenue": recent_revenue,
                },
            }
        except sqlite3.Error as exc:
            raise AuditLoggerError(f"Failed to compute business insights: {exc}") from exc

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _initialize_database(self) -> None:
        try:
            if self._url:
                from backend import postgres
                with self._connection() as conn:
                    postgres.migrate(conn)
                return
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            with self._connection() as conn:
                conn.executescript(_SCHEMA_SQL)
                conn.execute("CREATE TABLE IF NOT EXISTS notification_claims (session_id TEXT PRIMARY KEY, channel TEXT NOT NULL);")
                self._migrate_schema(conn)
            logger.debug("Audit database ready at %s", self._db_path)
        except sqlite3.Error as exc:
            raise AuditLoggerError(f"Failed to initialize audit database: {exc}") from exc

    @staticmethod
    def _migrate_schema(conn: sqlite3.Connection) -> None:
        """Apply additive schema migrations for existing databases."""
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(rescue_sessions)")
        }
        migrations = {
            "cart_value": "ALTER TABLE rescue_sessions ADD COLUMN cart_value REAL NOT NULL DEFAULT 0.0",
            "self_check_passed": "ALTER TABLE rescue_sessions ADD COLUMN self_check_passed INTEGER NOT NULL DEFAULT 1",
            "incremental_margin": "ALTER TABLE rescue_sessions ADD COLUMN incremental_margin REAL NOT NULL DEFAULT 0.0",
            "discount_cost": "ALTER TABLE rescue_sessions ADD COLUMN discount_cost REAL NOT NULL DEFAULT 0.0",
            "recovery_value": "ALTER TABLE rescue_sessions ADD COLUMN recovery_value REAL NOT NULL DEFAULT 0.0",
            "channel_used": "ALTER TABLE rescue_sessions ADD COLUMN channel_used TEXT NOT NULL DEFAULT 'none'",
            "consent_compliant": "ALTER TABLE rescue_sessions ADD COLUMN consent_compliant INTEGER NOT NULL DEFAULT 1",
            "confidence_score": "ALTER TABLE rescue_sessions ADD COLUMN confidence_score REAL NOT NULL DEFAULT 0.5",
            "top_features": "ALTER TABLE rescue_sessions ADD COLUMN top_features TEXT NOT NULL DEFAULT '{}'",
            "session_timeline": "ALTER TABLE rescue_sessions ADD COLUMN session_timeline TEXT NOT NULL DEFAULT '[]'",
        }
        for col, sql in migrations.items():
            if col not in columns:
                conn.execute(sql)

    @contextmanager
    def _connection(self) -> Generator[sqlite3.Connection | postgres.AuditConnection, None, None]:
        if self._url:
            from backend import postgres
            try:
                with postgres.connect(self._url) as conn:
                    yield conn
            except postgres.psycopg.Error as exc:
                raise AuditLoggerError("PostgreSQL audit operation failed") from exc
            return
        conn = sqlite3.connect(str(self._db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _validate_record(record: SessionAuditRecord) -> None:
        if not record.session_id or not record.session_id.strip():
            raise AuditLoggerError("session_id is required.")
        if not 0.0 <= record.risk_score <= 1.0:
            raise AuditLoggerError(
                f"risk_score must be between 0 and 1, got {record.risk_score}."
            )
        if not record.diagnosis.strip():
            raise AuditLoggerError("diagnosis is required.")
        if not record.selected_action.strip():
            raise AuditLoggerError("selected_action is required.")
        if record.decision_latency_ms < 0:
            raise AuditLoggerError("decision_latency_ms must be non-negative.")


# ---------------------------------------------------------------------------
# Smoke test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import tempfile

    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")

    with tempfile.TemporaryDirectory() as tmp:
        audit = AuditLogger(db_path=Path(tmp) / "test_audit.db")

        audit.log_session(
            SessionAuditRecord(
                session_id="sess-treatment-001",
                risk_score=0.72,
                diagnosis="PRICE_SHOPPING",
                selected_action="TARGETED_DISCOUNT",
                decision_latency_ms=18.4,
                is_holdout_control=False,
            )
        )
        audit.log_session(
            SessionAuditRecord(
                session_id="sess-control-001",
                risk_score=0.68,
                diagnosis="PRICE_SHOPPING",
                selected_action="DO_NOTHING",
                decision_latency_ms=15.2,
                is_holdout_control=True,
            )
        )

        audit.update_conversion("sess-treatment-001", converted=True, margin_impact=42.50)
        audit.update_conversion("sess-control-001", converted=False, margin_impact=-8.00)

        print("Dashboard:", audit.get_dashboard_metrics())
        print("Holdout lift:", audit.compute_holdout_margin_lift())
