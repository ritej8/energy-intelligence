"""Validated loading and scoring for the trained hourly anomaly model."""

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from numbers import Real
from pathlib import Path
from typing import Protocol, cast

import joblib
import numpy as np
import pandas as pd

from backend.app.services.simulation_features import MODEL_FEATURES

MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "modele_final.joblib"


class SimulationModelError(RuntimeError):
    """The trained artifact or an inference result violates the validated model contract."""


class ProbabilityEstimator(Protocol):
    classes_: np.ndarray
    n_features_in_: int

    def predict_proba(self, features: pd.DataFrame) -> np.ndarray: ...


@dataclass(frozen=True)
class SimulationModel:
    estimator: ProbabilityEstimator
    name: str
    threshold: float
    feature_names: tuple[str, ...]
    model_sha256: str
    positive_class_index: int

    def positive_probabilities(self, features: pd.DataFrame) -> np.ndarray:
        if tuple(features.columns) != self.feature_names:
            raise SimulationModelError("Inference features do not match the model's ordered feature contract.")
        values = features.to_numpy(dtype=np.float64)
        if not np.isfinite(values).all():
            raise SimulationModelError("Inference was requested with missing or non-finite features.")

        probabilities = np.asarray(self.estimator.predict_proba(features), dtype=np.float64)
        expected_shape = (len(features), len(self.estimator.classes_))
        if probabilities.shape != expected_shape:
            raise SimulationModelError(
                f"Model returned probability shape {probabilities.shape}; expected {expected_shape}."
            )
        scores = probabilities[:, self.positive_class_index]
        if not np.isfinite(scores).all() or np.any((scores < 0) | (scores > 1)):
            raise SimulationModelError("Model returned invalid positive-class probabilities.")
        return scores


def load_simulation_model(path: Path = MODEL_PATH) -> SimulationModel:
    if not path.is_file():
        raise SimulationModelError(f"Trained model artifact is not accessible: {path}")

    artifact_bytes = path.read_bytes()
    artifact = joblib.load(BytesIO(artifact_bytes))
    if not isinstance(artifact, dict):
        raise SimulationModelError("Trained model artifact must contain a metadata dictionary.")

    artifact_features = artifact.get("features")
    if not isinstance(artifact_features, (list, tuple)) or tuple(artifact_features) != MODEL_FEATURES:
        raise SimulationModelError("Trained model artifact has an unexpected feature order.")

    name = artifact.get("nom")
    if not isinstance(name, str) or not name.strip():
        raise SimulationModelError("Trained model artifact is missing its model name.")

    threshold_value = artifact.get("seuil_h")
    if isinstance(threshold_value, bool) or not isinstance(threshold_value, Real):
        raise SimulationModelError("Trained model artifact is missing its hourly anomaly threshold.")
    threshold = float(threshold_value)
    if not np.isfinite(threshold) or not 0 <= threshold <= 1:
        raise SimulationModelError("Trained model artifact has an invalid hourly anomaly threshold.")

    estimator_value = artifact.get("modele")
    if not callable(getattr(estimator_value, "predict_proba", None)):
        raise SimulationModelError("Trained model does not provide predict_proba().")
    if getattr(estimator_value, "n_features_in_", None) != len(MODEL_FEATURES):
        raise SimulationModelError("Trained model n_features_in_ does not match the feature contract.")

    model_feature_names = getattr(estimator_value, "feature_names_in_", None)
    if model_feature_names is not None:
        try:
            ordered_model_features = tuple(model_feature_names)
        except TypeError as exc:
            raise SimulationModelError("Trained model feature_names_in_ is not iterable.") from exc
        if ordered_model_features != MODEL_FEATURES:
            raise SimulationModelError("Trained model feature_names_in_ has an unexpected feature order.")

    classes = np.asarray(getattr(estimator_value, "classes_", ()))
    positive_class_indexes = np.flatnonzero(classes == 1)
    if len(positive_class_indexes) != 1:
        raise SimulationModelError("Trained model must expose exactly one positive class labeled 1.")

    return SimulationModel(
        estimator=cast(ProbabilityEstimator, estimator_value),
        name=name,
        threshold=threshold,
        feature_names=MODEL_FEATURES,
        model_sha256=sha256(artifact_bytes).hexdigest(),
        positive_class_index=int(positive_class_indexes[0]),
    )
