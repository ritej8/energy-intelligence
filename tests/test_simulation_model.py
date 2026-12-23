import os
from pathlib import Path

import pandas as pd
import pytest

from backend.app.services.simulation_features import MODEL_FEATURES
from backend.app.services.simulation_model import load_simulation_model


def test_real_artifact_loads_and_scores_a_reference_measurement():
    model_path = os.environ.get("ENERGYGUARD_MODEL_ARTIFACT")
    reference_path = os.environ.get("ENERGYGUARD_FEATURES_REFERENCE")
    if not model_path or not reference_path:
        pytest.skip(
            "Set ENERGYGUARD_MODEL_ARTIFACT and ENERGYGUARD_FEATURES_REFERENCE to validate "
            "the trained model artifact."
        )

    model_file = Path(model_path)
    reference_file = Path(reference_path)
    if not model_file.is_file() or not reference_file.is_file():
        raise FileNotFoundError("The configured model or feature-reference dataset does not exist.")

    model = load_simulation_model(model_file)
    reference = pd.read_parquet(
        reference_file,
        columns=["building_id", "timestamp", *MODEL_FEATURES],
        filters=[("building_id", "==", 108)],
    )
    sample = reference.loc[
        reference["timestamp"].eq(pd.Timestamp("2016-02-24 00:00")),
        list(MODEL_FEATURES),
    ]

    assert len(sample) == 1
    score = model.positive_probabilities(sample)[0]
    assert score == pytest.approx(0.517375326467209, abs=1e-12)
    assert model.threshold == pytest.approx(0.9058861159436232)
    assert score < model.threshold
