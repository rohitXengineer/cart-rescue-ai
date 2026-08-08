"""ML risk engine tests."""

from __future__ import annotations

import pytest

from backend.ml_risk_engine import ClickstreamFeatures, InvalidFeatureError, MLRiskEngine


def test_model_loads_and_predicts() -> None:
    engine = MLRiskEngine(auto_train=False)
    assert engine.is_ready

    prob = engine.predict_abandonment_probability(
        ClickstreamFeatures(
            time_on_page=120.0,
            idle_time=180.0,
            payment_failures=2,
            cart_value=249.99,
            viewed_shipping=False,
        )
    )
    assert 0.0 <= prob <= 1.0


def test_invalid_feature_bounds() -> None:
    engine = MLRiskEngine(auto_train=False)
    with pytest.raises(InvalidFeatureError):
        engine.predict_abandonment_probability(
            ClickstreamFeatures(
                time_on_page=-1.0,
                idle_time=10.0,
                payment_failures=0,
                cart_value=50.0,
                viewed_shipping=True,
            )
        )


def test_synthetic_data_shape() -> None:
    df = MLRiskEngine.generate_synthetic_clickstream(n_samples=200)
    assert len(df) == 200
    assert "abandoned" in df.columns
