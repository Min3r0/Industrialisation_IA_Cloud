"""Cas d'usage « prédire l'éligibilité d'une commande » (cellule 34 du notebook)."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Mapping

from express_delivery.abstractions.metrics_recorder import MetricsRecorder, NullMetricsRecorder
from express_delivery.abstractions.model_repository import LoadedModel
from express_delivery.abstractions.tracing import NullTracer, Tracer
from express_delivery.domain.models import PredictionResult
from express_delivery.ml.feature_frame import build_feature_frame


class PredictionService:
    def __init__(
        self,
        model: LoadedModel,
        threshold: float,
        metrics: MetricsRecorder | None = None,
        tracer: Tracer | None = None,
    ) -> None:
        self._model = model
        self._threshold = threshold
        self._metrics = metrics or NullMetricsRecorder()
        self._tracer = tracer or NullTracer()

    @property
    def model_version(self) -> str:
        return self._model.metadata.model_version

    def predict(self, order_id: str, features: Mapping[str, Any]) -> PredictionResult:
        with self._tracer.span("PredictionService.predict", {"model.version": self.model_version}) as span:
            start = time.perf_counter()
            frame = build_feature_frame([features], self._model.metadata.features)
            probability = float(self._model.estimator.predict_proba(frame)[0, 1])
            eligible = probability >= self._threshold
            result = PredictionResult(
                order_id=order_id,
                express_eligible=eligible,
                decision="oui" if eligible else "non",
                probability=round(probability, 4),
                model_version=self.model_version,
                predicted_at=datetime.now(timezone.utc),
                latency_ms=round((time.perf_counter() - start) * 1000, 3),
            )
            span.set_attribute("prediction.decision", result.decision)
        self._metrics.record_prediction(result.decision, result.probability, result.model_version)
        return result
