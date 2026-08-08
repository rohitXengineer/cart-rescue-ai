"""
Cart abandonment risk scoring powered by XGBoost.

Generates synthetic clickstream data for cold-start training, persists the
model to disk, and exposes a single ``predict_abandonment_probability`` API.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Mapping, Optional, Sequence, Union

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.calibration import CalibratedClassifierCV, IsotonicRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import train_test_split

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

FEATURE_COLUMNS: Final[tuple[str, ...]] = (
    "time_on_page",
    "idle_time",
    "payment_failures",
    "cart_value",
    "viewed_shipping",
    "idle_ratio",
    "value_per_minute",
    "payment_failure_rate",
    "shipping_friction",
    "engagement_score",
    "purchase_intent_score",
    "cart_margin_pct",
)

DERIVED_FEATURES: Final[tuple[str, ...]] = (
    "idle_ratio",
    "value_per_minute",
    "payment_failure_rate",
    "shipping_friction",
    "engagement_score",
    "purchase_intent_score",
    "cart_margin_pct",
)

TARGET_COLUMN: Final[str] = "abandoned"
DEFAULT_MODEL_FILENAME: Final[str] = "xgboost_abandonment.json"
DEFAULT_CALIBRATION_FILENAME: Final[str] = "calibration_isotonic.json"
DEFAULT_RANDOM_STATE: Final[int] = 42
DEFAULT_SYNTHETIC_SAMPLES: Final[int] = 10_000

FEATURE_BOUNDS: Final[dict[str, tuple[float, float]]] = {
    "time_on_page": (0.0, 3_600.0),
    "idle_time": (0.0, 3_600.0),
    "payment_failures": (0.0, 20.0),
    "cart_value": (0.0, 100_000.0),
    "viewed_shipping": (0.0, 1.0),
    "idle_ratio": (0.0, 1.0),
    "value_per_minute": (0.0, 100_000.0),
    "payment_failure_rate": (0.0, 10.0),
    "shipping_friction": (0.0, 1.0),
    "engagement_score": (0.0, 1.0),
    "purchase_intent_score": (0.0, 1.0),
    "cart_margin_pct": (0.0, 1.0),
}

MODEL_VERSION: Final[str] = "2.0.0"


# ---------------------------------------------------------------------------
# Domain types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ClickstreamFeatures:
    """Single checkout-session feature vector with engineered features."""

    time_on_page: float
    idle_time: float
    payment_failures: int
    cart_value: float
    viewed_shipping: bool
    cost_basis: float = 0.0
    segment: str = "standard"

    @property
    def idle_ratio(self) -> float:
        """Fraction of session time spent idle (0-1)."""
        return float(np.clip(self.idle_time / max(self.time_on_page, 1e-6), 0.0, 1.0))

    @property
    def value_per_minute(self) -> float:
        """Cart value per minute of active engagement."""
        active_time = max(self.time_on_page - self.idle_time, 1e-6)
        return float(np.clip(self.cart_value / (active_time / 60.0), 0.0, 100_000.0))

    @property
    def payment_failure_rate(self) -> float:
        """Payment failures per minute on page."""
        return self.payment_failures / max(self.time_on_page / 60.0, 1e-6)

    @property
    def shipping_friction(self) -> float:
        """Shipping concern signal: viewed shipping + high idle."""
        if not self.viewed_shipping:
            return 0.0
        return min(self.idle_ratio * 2.0, 1.0)

    @property
    def engagement_score(self) -> float:
        """Composite engagement score (0-1, higher = more engaged)."""
        active_ratio = 1.0 - self.idle_ratio
        time_factor = min(self.time_on_page / 300.0, 1.0)
        return (active_ratio * 0.6 + time_factor * 0.4)

    @property
    def purchase_intent_score(self) -> float:
        """Purchase intent signal (0-1, higher = more likely to buy)."""
        intent = 0.0
        if self.viewed_shipping:
            intent += 0.3
        if self.payment_failures == 0:
            intent += 0.2
        if self.idle_ratio < 0.3:
            intent += 0.2
        if self.time_on_page > 120:
            intent += 0.15
        if self.cart_value > 0:
            intent += 0.15
        return min(intent, 1.0)

    @property
    def cart_margin_pct(self) -> float:
        """Gross margin percentage (0-1)."""
        if self.cart_value <= 0:
            return 0.0
        return max(0.0, (self.cart_value - self.cost_basis) / self.cart_value)

    def to_dict(self) -> dict[str, float | int]:
        base = {
            "time_on_page": float(self.time_on_page),
            "idle_time": float(self.idle_time),
            "payment_failures": int(self.payment_failures),
            "cart_value": float(self.cart_value),
            "viewed_shipping": int(self.viewed_shipping),
            "cost_basis": float(self.cost_basis),
            "segment": hash(self.segment) % 1000 / 1000.0,  # numeric encoding
        }
        derived = {
            "idle_ratio": self.idle_ratio,
            "value_per_minute": self.value_per_minute,
            "payment_failure_rate": self.payment_failure_rate,
            "shipping_friction": self.shipping_friction,
            "engagement_score": self.engagement_score,
            "purchase_intent_score": self.purchase_intent_score,
            "cart_margin_pct": self.cart_margin_pct,
        }
        return {**base, **derived}

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame([self.to_dict()], columns=list(FEATURE_COLUMNS))


FeatureInput = Union[ClickstreamFeatures, Mapping[str, Any], pd.Series, pd.DataFrame]


class MLRiskEngineError(Exception):
    """Base exception for ML risk engine failures."""


class ModelNotReadyError(MLRiskEngineError):
    """Raised when inference is requested before a model is available."""


class InvalidFeatureError(MLRiskEngineError):
    """Raised when input features are missing, malformed, or out of range."""


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class MLRiskEngine:
    """
    Production-ready cart abandonment classifier.

    On initialization the engine attempts to load ``xgboost_abandonment.json``
    from ``model_dir``. When the artifact is absent and ``auto_train`` is
    enabled, synthetic clickstream data is generated and a new model is fit.
    """

    def __init__(
        self,
        model_dir: Path | str | None = None,
        model_filename: str = DEFAULT_MODEL_FILENAME,
        auto_train: bool = True,
        random_state: int = DEFAULT_RANDOM_STATE,
    ) -> None:
        self._model_dir = Path(model_dir) if model_dir is not None else Path(__file__).resolve().parent
        self._model_path = self._model_dir / model_filename
        self._calibration_path = self._model_dir / DEFAULT_CALIBRATION_FILENAME
        self._random_state = random_state
        self._model: Optional[xgb.XGBClassifier] = None
        self._calibrator: Optional[IsotonicRegression] = None
        self._training_metrics: dict[str, float] = {}
        self._feature_importance: dict[str, float] = {}

        if self._model_path.exists():
            self.load_model()
        elif auto_train:
            logger.info("No persisted model at %s; training on synthetic data.", self._model_path)
            self.train()
        else:
            logger.warning("No model loaded and auto_train=False; predictions will fail until train().")

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def model_path(self) -> Path:
        return self._model_path

    @property
    def is_ready(self) -> bool:
        return self._model is not None

    @property
    def training_metrics(self) -> dict[str, float]:
        return dict(self._training_metrics)

    @property
    def feature_importance(self) -> dict[str, float]:
        return dict(self._feature_importance)

    @property
    def model_version(self) -> str:
        return self._training_metrics.get("model_version", MODEL_VERSION)

    # ------------------------------------------------------------------
    # Synthetic data
    # ------------------------------------------------------------------

    @staticmethod
    def generate_synthetic_clickstream(
        n_samples: int = DEFAULT_SYNTHETIC_SAMPLES,
        random_state: int = DEFAULT_RANDOM_STATE,
    ) -> pd.DataFrame:
        """
        Build a labeled clickstream dataset with realistic abandonment signals.

        Generates segment-specific patterns:
        - budget_shoppers: high time on page, low cart value, price-sensitive
        - premium_shoppers: high cart value, low idle, shipping-sensitive
        - impulsive_shoppers: low time on page, high conversion
        - risk_averse: payment failures common, high abandonment after failure
        """
        if n_samples < 100:
            raise ValueError("n_samples must be at least 100 for stable training.")

        rng = np.random.default_rng(random_state)
        segments = rng.choice(
            ["budget", "premium", "impulsive", "risk_averse"],
            size=n_samples,
            p=[0.35, 0.25, 0.20, 0.20],
        )

        time_on_page = np.zeros(n_samples)
        idle_time = np.zeros(n_samples)
        payment_failures = np.zeros(n_samples)
        cart_value = np.zeros(n_samples)
        viewed_shipping = np.zeros(n_samples)
        cost_basis = np.zeros(n_samples)

        for i, seg in enumerate(segments):
            if seg == "budget":
                time_on_page[i] = rng.uniform(120.0, 900.0)
                idle_time[i] = rng.uniform(60.0, 400.0)
                payment_failures[i] = rng.poisson(lam=0.2)
                cart_value[i] = rng.lognormal(mean=3.0, sigma=0.6)
                viewed_shipping[i] = rng.binomial(n=1, p=0.7)
                cost_basis[i] = cart_value[i] * rng.uniform(0.5, 0.7)
            elif seg == "premium":
                time_on_page[i] = rng.uniform(60.0, 400.0)
                idle_time[i] = rng.uniform(20.0, 150.0)
                payment_failures[i] = rng.poisson(lam=0.1)
                cart_value[i] = rng.lognormal(mean=4.5, sigma=0.8)
                viewed_shipping[i] = rng.binomial(n=1, p=0.9)
                cost_basis[i] = cart_value[i] * rng.uniform(0.6, 0.8)
            elif seg == "impulsive":
                time_on_page[i] = rng.uniform(15.0, 180.0)
                idle_time[i] = rng.uniform(5.0, 80.0)
                payment_failures[i] = rng.poisson(lam=0.15)
                cart_value[i] = rng.lognormal(mean=3.5, sigma=0.7)
                viewed_shipping[i] = rng.binomial(n=1, p=0.4)
                cost_basis[i] = cart_value[i] * rng.uniform(0.55, 0.75)
            else:
                time_on_page[i] = rng.uniform(90.0, 600.0)
                idle_time[i] = rng.uniform(40.0, 300.0)
                payment_failures[i] = rng.poisson(lam=0.8)
                cart_value[i] = rng.lognormal(mean=3.5, sigma=0.7)
                viewed_shipping[i] = rng.binomial(n=1, p=0.6)
                cost_basis[i] = cart_value[i] * rng.uniform(0.5, 0.7)

        # Compute engineered features
        idle_ratio = np.clip(idle_time / np.maximum(time_on_page, 1e-6), 0, 1)
        value_per_minute = cart_value / np.maximum((time_on_page - idle_time) / 60.0, 1e-6)
        payment_failure_rate = payment_failures / np.maximum(time_on_page / 60.0, 1e-6)
        shipping_friction = np.where(viewed_shipping, np.clip(idle_ratio * 2.0, 0, 1), 0.0)
        engagement_score = np.clip((1.0 - idle_ratio) * 0.6 + np.clip(time_on_page / 300.0, 0, 1) * 0.4, 0, 1)
        purchase_intent = np.minimum(
            0.3 * viewed_shipping
            + 0.2 * (payment_failures == 0)
            + 0.2 * (idle_ratio < 0.3)
            + 0.15 * (time_on_page > 120)
            + 0.15 * (cart_value > 0),
            1.0,
        )
        cart_margin_pct = np.clip((cart_value - cost_basis) / np.maximum(cart_value, 1e-6), 0, 1)

        # Segment-specific abandonment patterns
        logit = (
            -1.2
            + 0.003 * idle_time
            + 0.9 * payment_failures
            - 0.002 * time_on_page
            + 0.0001 * cart_value
            - 0.8 * viewed_shipping
            + 1.5 * idle_ratio
            - 0.5 * engagement_score
            - 0.3 * purchase_intent
            + 0.4 * shipping_friction
            - 0.2 * cart_margin_pct
            + rng.normal(0.0, 0.4, size=n_samples)
        )

        # Segment adjustments
        seg_adj = {"budget": 0.5, "premium": -0.3, "impulsive": -0.4, "risk_averse": 1.2}
        for i, seg in enumerate(segments):
            logit[i] += seg_adj[seg]

        abandon_prob = 1.0 / (1.0 + np.exp(-logit))
        abandoned = rng.binomial(n=1, p=np.clip(abandon_prob, 0.01, 0.99)).astype(int)

        return pd.DataFrame(
            {
                "time_on_page": np.round(time_on_page, 2),
                "idle_time": np.round(idle_time, 2),
                "payment_failures": payment_failures.astype(int),
                "cart_value": np.round(cart_value, 2),
                "viewed_shipping": viewed_shipping.astype(int),
                "cost_basis": np.round(cost_basis, 2),
                "segment": segments,
                "idle_ratio": np.round(idle_ratio, 4),
                "value_per_minute": np.round(value_per_minute, 2),
                "payment_failure_rate": np.round(payment_failure_rate, 4),
                "shipping_friction": np.round(shipping_friction, 4),
                "engagement_score": np.round(engagement_score, 4),
                "purchase_intent_score": np.round(purchase_intent, 4),
                "cart_margin_pct": np.round(cart_margin_pct, 4),
                TARGET_COLUMN: abandoned,
            }
        )

    # ------------------------------------------------------------------
    # Training / persistence
    # ------------------------------------------------------------------

    def train(
        self,
        df: Optional[pd.DataFrame] = None,
        test_size: float = 0.2,
        n_samples: int = DEFAULT_SYNTHETIC_SAMPLES,
    ) -> dict[str, float]:
        """
        Fit an XGBoost classifier with feature engineering, calibration, and
        persist it to disk.

        Returns validation metrics (ROC-AUC, accuracy, Brier score, calibration error).
        """
        dataset = df.copy() if df is not None else self.generate_synthetic_clickstream(
            n_samples=n_samples,
            random_state=self._random_state,
        )
        self._validate_training_frame(dataset)

        features = dataset[list(FEATURE_COLUMNS)]
        labels = dataset[TARGET_COLUMN].astype(int)

        x_train, x_val, y_train, y_val = train_test_split(
            features,
            labels,
            test_size=test_size,
            random_state=self._random_state,
            stratify=labels,
        )

        model = xgb.XGBClassifier(
            objective="binary:logistic",
            eval_metric="auc",
            n_estimators=200,
            max_depth=5,
            learning_rate=0.06,
            subsample=0.85,
            colsample_bytree=0.85,
            reg_lambda=1.5,
            reg_alpha=0.5,
            random_state=self._random_state,
            n_jobs=-1,
        )

        try:
            model.fit(x_train, y_train, eval_set=[(x_val, y_val)], verbose=False)
        except xgb.core.XGBoostError as exc:
            raise MLRiskEngineError(f"XGBoost training failed: {exc}") from exc

        val_probs = model.predict_proba(x_val)[:, 1]
        val_preds = (val_probs >= 0.5).astype(int)

        # Calibrate probabilities with isotonic regression
        calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
        try:
            calibrated_probs = calibrator.fit_transform(val_probs, y_val)
        except Exception:
            calibrated_probs = val_probs
            calibrator = None

        metrics = {
            "roc_auc": float(roc_auc_score(y_val, val_probs)),
            "accuracy": float((val_preds == y_val).mean()),
            "brier_score": float(brier_score_loss(y_val, val_probs)),
            "calibrated_brier": float(brier_score_loss(y_val, calibrated_probs)) if calibrator else float("nan"),
            "log_loss": float(log_loss(y_val, np.clip(val_probs, 1e-7, 1 - 1e-7))),
            "train_rows": float(len(x_train)),
            "val_rows": float(len(x_val)),
            "positive_rate": float(labels.mean()),
            "model_version": MODEL_VERSION,
        }

        self._model = model
        self._calibrator = calibrator
        self._training_metrics = metrics
        self._feature_importance = dict(
            zip(features.columns.tolist(), model.feature_importances_.tolist())
        )
        self.save_model()

        logger.info(
            "Model v%s trained (ROC-AUC=%.3f, Brier=%.3f, Cal Brier=%.3f) and saved to %s",
            MODEL_VERSION,
            metrics["roc_auc"],
            metrics["brier_score"],
            metrics["calibrated_brier"],
            self._model_path,
        )
        return metrics

    def save_model(self) -> None:
        """Serialize the trained booster and calibrator to disk."""
        if self._model is None:
            raise ModelNotReadyError("Cannot save: no trained model in memory.")

        self._model_dir.mkdir(parents=True, exist_ok=True)
        try:
            self._model.save_model(str(self._model_path))
            if self._calibrator is not None:
                import joblib
                joblib.dump(self._calibrator, str(self._calibration_path))
        except (OSError, xgb.core.XGBoostError, Exception) as exc:
            raise MLRiskEngineError(f"Failed to save model to {self._model_path}: {exc}") from exc

        logger.debug("Model saved to %s", self._model_path)

    def load_model(self) -> None:
        """Load a previously trained booster and calibrator from disk."""
        if not self._model_path.exists():
            raise MLRiskEngineError(f"Model file not found: {self._model_path}")

        model = xgb.XGBClassifier()
        try:
            model.load_model(str(self._model_path))
        except (OSError, xgb.core.XGBoostError) as exc:
            raise MLRiskEngineError(f"Failed to load model from {self._model_path}: {exc}") from exc

        self._model = model

        # Load calibrator if available
        if self._calibration_path.exists():
            try:
                import joblib
                self._calibrator = joblib.load(str(self._calibration_path))
            except Exception:
                self._calibrator = None
        else:
            self._calibrator = None

        logger.info("Loaded abandonment model v%s from %s", MODEL_VERSION, self._model_path)

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    def predict_abandonment_probability(self, features: FeatureInput) -> float:
        """
        Return the calibrated probability that the shopper will abandon the cart (0–1).

        Accepts a ``ClickstreamFeatures`` instance, mapping, Series, or
        single-row DataFrame.
        """
        result = self.predict_with_confidence(features)
        return float(result["probability"])

    def predict_with_confidence(self, features: FeatureInput) -> dict[str, Any]:
        """
        Return probability with confidence interval and feature contributions.

        Returns:
            dict with keys: probability, confidence_lower, confidence_upper,
            confidence_score, top_features
        """
        if self._model is None:
            raise ModelNotReadyError(
                "Model is not ready. Call train() or ensure the model file exists."
            )

        frame = self._coerce_feature_frame(features)
        self._validate_inference_frame(frame)

        try:
            raw_probs = self._model.predict_proba(frame[list(FEATURE_COLUMNS)])[:, 1]
        except xgb.core.XGBoostError as exc:
            raise MLRiskEngineError(f"Prediction failed: {exc}") from exc

        # Calibrate if available
        if self._calibrator is not None:
            calibrated = self._calibrator.predict(np.clip(raw_probs, 0.0, 1.0))
            probability = float(np.clip(calibrated[0], 0.0, 1.0))
        else:
            probability = float(np.clip(raw_probs[0], 0.0, 1.0))

        # Confidence interval based on calibration spread
        if self._calibrator is not None and hasattr(self._calibrator, "y_min_") and hasattr(self._calibrator, "y_max_"):
            y_min = float(np.clip(self._calibrator.y_min_[0] if hasattr(self._calibrator, 'y_min_') else 0.0, 0.0, 1.0))
            y_max = float(np.clip(self._calibrator.y_max_[0] if hasattr(self._calibrator, 'y_max_') else 1.0, 0.0, 1.0))
            confidence_lower = max(0.0, probability - abs(probability - y_min) * 0.5)
            confidence_upper = min(1.0, probability + abs(y_max - probability) * 0.5)
        else:
            confidence_lower = max(0.0, probability - 0.1)
            confidence_upper = min(1.0, probability + 0.1)

        confidence_score = float(np.clip(1.0 - abs(probability - 0.5) * 1.5, 0.0, 1.0))

        # Top contributing features
        importances = self._model.feature_importances_
        feature_contribs = {}
        for col, imp in zip(FEATURE_COLUMNS, importances):
            if col in frame.columns:
                val = float(frame[col].iloc[0])
                feature_contribs[col] = {"importance": float(imp), "value": val}

        top_features = dict(
            sorted(feature_contribs.items(), key=lambda x: x[1]["importance"], reverse=True)[:5]
        )

        return {
            "probability": probability,
            "raw_probability": float(raw_probs[0]),
            "confidence_lower": confidence_lower,
            "confidence_upper": confidence_upper,
            "confidence_score": confidence_score,
            "top_features": top_features,
            "model_version": self.model_version,
        }

    def predict_abandonment_probabilities(
        self,
        features: FeatureInput | Sequence[FeatureInput],
    ) -> np.ndarray:
        """Batch variant of ``predict_abandonment_probability``."""
        if self._model is None:
            raise ModelNotReadyError(
                "Model is not ready. Call train() or ensure the model file exists."
            )

        frame = self._coerce_feature_frame(features)
        self._validate_inference_frame(frame)

        try:
            probabilities = self._model.predict_proba(frame[list(FEATURE_COLUMNS)])[:, 1]
        except xgb.core.XGBoostError as exc:
            raise MLRiskEngineError(f"Prediction failed: {exc}") from exc

        if self._calibrator is not None:
            probabilities = self._calibrator.predict(np.clip(probabilities, 0.0, 1.0))

        return np.clip(probabilities.astype(float), 0.0, 1.0)

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_training_frame(df: pd.DataFrame) -> None:
        required = list(FEATURE_COLUMNS) + [TARGET_COLUMN]
        missing = [col for col in required if col not in df.columns]
        if missing:
            raise InvalidFeatureError(f"Training frame missing columns: {missing}")

        if df[list(FEATURE_COLUMNS)].isnull().any().any():
            raise InvalidFeatureError("Training frame contains null feature values.")

        if not set(df[TARGET_COLUMN].dropna().unique()).issubset({0, 1}):
            raise InvalidFeatureError(f"{TARGET_COLUMN} must be binary (0 or 1).")

        if len(df) < 100:
            raise InvalidFeatureError("Training frame must contain at least 100 rows.")

    @staticmethod
    def _validate_inference_frame(df: pd.DataFrame) -> None:
        missing = [col for col in FEATURE_COLUMNS if col not in df.columns]
        if missing:
            raise InvalidFeatureError(f"Inference input missing columns: {missing}")

        if df[list(FEATURE_COLUMNS)].isnull().any().any():
            raise InvalidFeatureError("Inference input contains null feature values.")

        if len(df) == 0:
            raise InvalidFeatureError("Inference input must contain at least one row.")

        for column, (lower, upper) in FEATURE_BOUNDS.items():
            if column not in df.columns:
                continue
            values = df[column].astype(float)
            if ((values < lower) | (values > upper)).any():
                raise InvalidFeatureError(
                    f"Column '{column}' has values outside allowed range [{lower}, {upper}]."
                )

    @staticmethod
    def _coerce_feature_frame(features: FeatureInput | Sequence[FeatureInput]) -> pd.DataFrame:
        if isinstance(features, ClickstreamFeatures):
            return features.to_frame()

        if isinstance(features, pd.DataFrame):
            frame = features.copy()
        elif isinstance(features, pd.Series):
            frame = features.to_frame().T
        elif isinstance(features, Mapping):
            frame = pd.DataFrame([dict(features)])
        elif isinstance(features, Sequence) and features and isinstance(features[0], ClickstreamFeatures):
            frame = pd.DataFrame([row.to_dict() for row in features])
        elif isinstance(features, Sequence) and features and isinstance(features[0], Mapping):
            frame = pd.DataFrame(list(features))
        else:
            raise InvalidFeatureError(
                "Features must be ClickstreamFeatures, mapping, Series, DataFrame, "
                "or a sequence of those types."
            )

        # Normalize boolean shipping flag to 0/1 for the booster.
        if "viewed_shipping" in frame.columns:
            frame["viewed_shipping"] = frame["viewed_shipping"].astype(int)

        return frame

    @staticmethod
    def load_real_dataset(path: str | Path, format: str = "auto") -> pd.DataFrame:
        """
        Load a real e-commerce dataset from disk.

        Supported formats:
        - CSV (``format="csv"``)
        - Parquet (``format="parquet"``)
        - Auto-detected from file extension when ``format="auto"``

        Expected columns (case-insensitive):
        - session_id
        - time_on_page
        - idle_time
        - payment_failures
        - cart_value
        - viewed_shipping
        - abandoned (target: 0/1)
        - cost_basis (optional)
        - segment (optional)
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Dataset not found: {path}")

        if format == "auto":
            format = path.suffix.lower().lstrip(".")

        try:
            if format in ("csv", ".csv"):
                df = pd.read_csv(path)
            elif format in ("parquet", ".parquet", ".pq"):
                df = pd.read_parquet(path)
            else:
                raise MLRiskEngineError(f"Unsupported dataset format: {format}")
        except Exception as exc:
            raise MLRiskEngineError(f"Failed to load dataset from {path}: {exc}") from exc

        column_map = {col.lower(): col for col in df.columns}
        required = ["time_on_page", "idle_time", "payment_failures", "cart_value", "viewed_shipping", "abandoned"]
        for col in required:
            if col not in column_map:
                raise InvalidFeatureError(
                    f"Dataset missing required column '{col}'. Found: {list(df.columns)}"
                )

        df = df.rename(columns={column_map["abandoned"]: TARGET_COLUMN})
        df = df.rename(columns={column_map["time_on_page"]: "time_on_page"})
        df = df.rename(columns={column_map["idle_time"]: "idle_time"})
        df = df.rename(columns={column_map["payment_failures"]: "payment_failures"})
        df = df.rename(columns={column_map["cart_value"]: "cart_value"})
        df = df.rename(columns={column_map["viewed_shipping"]: "viewed_shipping"})

        if "cost_basis" in column_map:
            df = df.rename(columns={column_map["cost_basis"]: "cost_basis"})
        else:
            df["cost_basis"] = df["cart_value"] * 0.6

        if "segment" in column_map:
            df = df.rename(columns={column_map["segment"]: "segment"})
        else:
            df["segment"] = "standard"

        df["viewed_shipping"] = df["viewed_shipping"].astype(int)
        df[TARGET_COLUMN] = df[TARGET_COLUMN].astype(int)

        df = MLRiskEngine._compute_derived_features(df)

        logger.info("Loaded %d rows from %s", len(df), path)
        return df

    @staticmethod
    def _compute_derived_features(df: pd.DataFrame) -> pd.DataFrame:
        """Compute engineered features from raw clickstream columns."""
        time_on_page = df["time_on_page"].astype(float)
        idle_time = df["idle_time"].astype(float)
        payment_failures = df["payment_failures"].astype(float)
        cart_value = df["cart_value"].astype(float)
        viewed_shipping = df["viewed_shipping"].astype(int)
        cost_basis = df["cost_basis"].astype(float)

        idle_ratio = np.clip(idle_time / np.maximum(time_on_page, 1e-6), 0, 1)
        active_time = np.maximum(time_on_page - idle_time, 1e-6)
        value_per_minute = np.clip(cart_value / (active_time / 60.0), 0.0, 100_000.0)
        payment_failure_rate = np.clip(payment_failures / np.maximum(time_on_page / 60.0, 1e-6), 0.0, 10.0)
        shipping_friction = np.where(viewed_shipping.astype(bool), np.clip(idle_ratio * 2.0, 0, 1), 0.0)
        engagement_score = np.clip((1.0 - idle_ratio) * 0.6 + np.clip(time_on_page / 300.0, 0, 1) * 0.4, 0, 1)
        purchase_intent = np.minimum(
            0.3 * viewed_shipping
            + 0.2 * (payment_failures == 0)
            + 0.2 * (idle_ratio < 0.3)
            + 0.15 * (time_on_page > 120)
            + 0.15 * (cart_value > 0),
            1.0,
        )
        cart_margin_pct = np.clip((cart_value - cost_basis) / np.maximum(cart_value, 1e-6), 0, 1)

        df = df.copy()
        df["idle_ratio"] = np.round(idle_ratio, 4)
        df["value_per_minute"] = np.round(value_per_minute, 2)
        df["payment_failure_rate"] = np.round(payment_failure_rate, 4)
        df["shipping_friction"] = np.round(shipping_friction, 4)
        df["engagement_score"] = np.round(engagement_score, 4)
        df["purchase_intent_score"] = np.round(purchase_intent, 4)
        df["cart_margin_pct"] = np.round(cart_margin_pct, 4)
        return df

    def train_on_real_data(
        self,
        dataset_path: str | Path,
        test_size: float = 0.2,
        format: str = "auto",
    ) -> dict[str, float]:
        """
        Train the model on a real dataset from disk.

        The dataset must contain the columns described in ``load_real_dataset``.
        """
        df = self.load_real_dataset(dataset_path, format=format)
        return self.train(df=df, test_size=test_size)


# ---------------------------------------------------------------------------
# Module entry point (smoke test)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")

    engine = MLRiskEngine()
    sample = ClickstreamFeatures(
        time_on_page=120.0,
        idle_time=180.0,
        payment_failures=2,
        cart_value=249.99,
        viewed_shipping=False,
    )
    risk = engine.predict_abandonment_probability(sample)
    print(f"Abandonment probability: {risk:.4f}")
    print(f"Training metrics: {engine.training_metrics}")
