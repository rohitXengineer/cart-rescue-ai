"""Reproducible synthetic smoke evaluation and warm, sequential prediction timing."""
import json
import platform
from time import perf_counter_ns

import numpy as np
import xgboost
from sklearn.metrics import brier_score_loss, roc_auc_score

from backend.ml_risk_engine import ClickstreamFeatures, MLRiskEngine


def evaluate():
    engine = MLRiskEngine(auto_train=False)
    assert engine.is_ready
    frame = engine.generate_synthetic_clickstream(n_samples=500, random_state=2026)
    rows = [ClickstreamFeatures(
        row.time_on_page, row.idle_time, row.payment_failures, row.cart_value,
        bool(row.viewed_shipping), row.cost_basis, row.segment
    ) for row in frame.itertuples()]
    predict = engine.predict_abandonment_probability
    for row in rows[:20]:
        predict(row)
    times, scores = [], []
    for row in rows:
        start = perf_counter_ns()
        scores.append(predict(row))
        times.append((perf_counter_ns() - start) / 1e6)
    return {
        "dataset": "synthetic", "seed": 2026, "samples": len(rows),
        "python": platform.python_version(), "platform": platform.system(),
        "xgboost": xgboost.__version__,
        "roc_auc": roc_auc_score(frame.abandoned, scores),
        "brier": brier_score_loss(frame.abandoned, scores),
        "warm_prediction_ms": dict(zip(["p50", "p95", "p99"], np.percentile(times, [50, 95, 99]).tolist())),
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
