"""Composition root de l'entraînement : assemble un entraîneur et son outil de suivi (ADR-0007, ADR-0013).

Partagé par les scripts qui entraînent un modèle (`scripts/train.py`, `scripts/retrain.py`).
C'est ici, et non dans `ml/`, que l'on choisit l'implémentation de suivi (MLflow ou nulle) :
la couche `ml/` ne connaît que le port `ExperimentTracker`.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import sklearn

from express_delivery.abstractions.experiment_tracker import ExperimentTracker
from express_delivery.abstractions.model_repository import ModelRepository
from express_delivery.config import TrainingSettings
from express_delivery.domain.features import FEATURE_COLUMNS, TARGET_COLUMN
from express_delivery.domain.models import ModelMetadata
from express_delivery.infrastructure.tracking.null_tracker import NullExperimentTracker
from express_delivery.ml.evaluator import ModelEvaluator
from express_delivery.ml.pipeline_factory import PipelineFactory
from express_delivery.ml.splitter import TrainTestSplitter
from express_delivery.ml.trainer import ModelTrainer, TrainingResult

logger = logging.getLogger(__name__)


def build_tracker(settings: TrainingSettings, enabled: bool) -> ExperimentTracker:
    """Suivi MLflow si `enabled`, sinon suivi nul. MLflow n'est importé que si nécessaire (ADR-0007)."""
    if not enabled:
        logger.warning("Suivi MLflow désactivé.")
        return NullExperimentTracker()
    # pylint: disable-next=import-outside-toplevel
    from express_delivery.infrastructure.tracking.mlflow_tracker import MlflowExperimentTracker

    return MlflowExperimentTracker(settings.mlflow_tracking_uri, settings.mlflow_experiment)


def build_trainer(settings: TrainingSettings, tracker: ExperimentTracker) -> ModelTrainer:
    """Entraîneur avec les réglages du projet (graine, 20 % de test)."""
    return ModelTrainer(
        pipeline_factory=PipelineFactory(random_state=settings.random_seed),
        splitter=TrainTestSplitter(test_size=0.20, random_state=settings.random_seed),
        evaluator=ModelEvaluator(),
        tracker=tracker,
    )


def publish_model(repository: ModelRepository, version: str, result: TrainingResult) -> None:
    """Publie le résultat d'un entraînement comme version `version`, avec son manifeste (ADR-0002)."""
    repository.save(result.pipeline, ModelMetadata(
        model_version=version,
        model_type=PipelineFactory.MODEL_TYPE,
        target=TARGET_COLUMN,
        features=FEATURE_COLUMNS,
        metrics=result.metrics,
        trained_at=datetime.now(timezone.utc).isoformat(),  # date-time attendu par la ModelCard (openapi.yml)
        sklearn_version=sklearn.__version__,
        mlflow_run_id=result.run_id,
    ), result.reference_profile)
