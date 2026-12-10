"""Cas d'usage « prédire l'éligibilité d'une commande » (cellules 34 et 46 du notebook)."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from express_delivery.abstractions.metrics_recorder import MetricsRecorder, NullMetricsRecorder
from express_delivery.abstractions.model_repository import LoadedModel
from express_delivery.abstractions.prediction_store import PredictionStore
from express_delivery.abstractions.tracing import NullTracer, Tracer
from express_delivery.domain.model_card import ModelCard
from express_delivery.domain.models import PredictionResult
from express_delivery.ml.feature_frame import build_feature_frame

OrderToPredict = tuple[str, Mapping[str, Any]]  # (order_id, 12 variables du modèle)


class PredictionService:
    """Applique le modèle chargé et le seuil de décision, puis historise chaque prédiction."""

    def __init__(
        self,
        model: LoadedModel,
        threshold: float,
        metrics: MetricsRecorder | None = None,
        tracer: Tracer | None = None,
        history: PredictionStore | None = None,
    ) -> None:
        self._model = model
        self._threshold = threshold
        self._metrics = metrics or NullMetricsRecorder()
        self._tracer = tracer or NullTracer()
        self._history = history

    @property
    def model_version(self) -> str:
        """Version du modèle en service (MODEL_VERSION)."""
        return self._model.metadata.model_version

    def model_card(self) -> ModelCard:
        """Métadonnées et métriques du modèle en service (GET /v1/model)."""
        return ModelCard.from_metadata(self._model.metadata, self._threshold)

    def predict(self, order_id: str, features: Mapping[str, Any]) -> PredictionResult:
        """Prédiction d'une commande (POST /v1/predictions)."""
        return self.predict_many([(order_id, features)])[0]

    def predict_many(self, orders: Sequence[OrderToPredict]) -> list[PredictionResult]:
        """Prédiction d'un lot en un seul appel au modèle, résultats dans l'ordre des commandes."""
        attributes = {"model.version": self.model_version, "batch.size": len(orders)}
        with self._tracer.span("PredictionService.predict", attributes) as span:
            start = time.perf_counter()
            frame = build_feature_frame([features for _, features in orders], self._model.metadata.features)
            probabilities = self._model.estimator.predict_proba(frame)[:, 1]
            latency_ms = round((time.perf_counter() - start) * 1000, 3)
            predicted_at = datetime.now(timezone.utc)
            results = [
                self._result(order_id, float(probability), predicted_at, latency_ms)
                for (order_id, _), probability in zip(orders, probabilities)
            ]
            if len(results) == 1:
                span.set_attribute("prediction.decision", results[0].decision)
        for result in results:
            self._metrics.record_prediction(result.decision, result.probability, result.model_version)
            if self._history is not None:
                self._history.save(result)
        return results

    def _result(self, order_id: str, probability: float, predicted_at: datetime, latency_ms: float) -> PredictionResult:
        eligible = probability >= self._threshold
        return PredictionResult(
            order_id=order_id,
            express_eligible=eligible,
            decision="oui" if eligible else "non",
            probability=round(probability, 4),
            model_version=self.model_version,
            predicted_at=predicted_at,
            latency_ms=latency_ms,
        )
