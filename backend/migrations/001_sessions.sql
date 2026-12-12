CREATE TABLE IF NOT EXISTS rescue_sessions (
    id                  BIGSERIAL PRIMARY KEY,
    session_id          TEXT    NOT NULL UNIQUE,
    timestamp           TEXT    NOT NULL,
    risk_score          DOUBLE PRECISION    NOT NULL,
    diagnosis           TEXT    NOT NULL,
    selected_action     TEXT    NOT NULL,
    is_holdout_control  INTEGER NOT NULL DEFAULT 0,
    converted           INTEGER NOT NULL DEFAULT 0,
    margin_impact       DOUBLE PRECISION    NOT NULL DEFAULT 0.0,
    decision_latency_ms DOUBLE PRECISION    NOT NULL,
    cart_value          DOUBLE PRECISION    NOT NULL DEFAULT 0.0,
    self_check_passed   INTEGER NOT NULL DEFAULT 1,
    incremental_margin  DOUBLE PRECISION    NOT NULL DEFAULT 0.0,
    discount_cost       DOUBLE PRECISION    NOT NULL DEFAULT 0.0,
    recovery_value      DOUBLE PRECISION    NOT NULL DEFAULT 0.0,
    channel_used        TEXT    NOT NULL DEFAULT 'none',
    consent_compliant   INTEGER NOT NULL DEFAULT 1,
    confidence_score    DOUBLE PRECISION    NOT NULL DEFAULT 0.5,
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
