"""Publication et vérification du profil de référence avec le modèle (ADR-0017, ADR-0002)."""
import json

import pytest
import sklearn

from express_delivery.abstractions.model_repository import ModelNotFoundError
from express_delivery.domain.features import FEATURE_COLUMNS, TARGET_COLUMN
from express_delivery.domain.models import ModelMetadata
from express_delivery.infrastructure.filesystem.model_repository import FileModelRepository
from express_delivery.ml.dataset import clean_orders_data, generate_orders_dataset
from tests.conftest import build_test_trainer
from tests.fakes import RecordingExperimentTracker


@pytest.fixture(scope="module")
def result():
    data = clean_orders_data(generate_orders_dataset(n_rows=1500))
    return build_test_trainer(RecordingExperimentTracker()).train(data)


def _metadata(version, result):
    return ModelMetadata(version, "Logistic regression", TARGET_COLUMN, FEATURE_COLUMNS, result.metrics,
                         "2026-12-08T00:00:00+00:00", sklearn.__version__)


def test_training_result_carries_a_profile(result):
    assert result.reference_profile is not None and result.reference_profile.rows > 0


def test_profile_is_saved_and_reloaded(tmp_path, result):
    repository = FileModelRepository(tmp_path)
    repository.save(result.pipeline, _metadata("2.0.0", result), result.reference_profile)
    assert repository.load_reference_profile("2.0.0") == result.reference_profile
    assert repository.load("2.0.0").metadata.model_version == "2.0.0"


def test_version_without_profile_returns_none(tmp_path, result):
    repository = FileModelRepository(tmp_path)
    repository.save(result.pipeline, _metadata("1.0.0", result))
    assert repository.load_reference_profile("1.0.0") is None


def test_tampered_profile_is_refused(tmp_path, result):
    repository = FileModelRepository(tmp_path)
    repository.save(result.pipeline, _metadata("2.0.0", result), result.reference_profile)
    path = tmp_path / "2.0.0" / "reference_profile.json"
    content = json.loads(path.read_text(encoding="utf-8"))
    content["positive_rate"] = 0.99
    path.write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(ModelNotFoundError):
        repository.load_reference_profile("2.0.0")
