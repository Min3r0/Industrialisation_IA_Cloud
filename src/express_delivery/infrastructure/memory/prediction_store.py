"""Implémentation en mémoire de PredictionStore, pour les tests unitaires."""
from __future__ import annotations

from express_delivery.abstractions.prediction_store import PredictionStore
from express_delivery.domain.models import PredictionResult


class InMemoryPredictionStore(PredictionStore):
    """Dictionnaire order_id → dernière prédiction : rien n'est persisté."""

    def __init__(self) -> None:
        self._predictions: dict[str, PredictionResult] = {}

    def save(self, prediction: PredictionResult) -> None:
        self._predictions[prediction.order_id] = prediction

    def get(self, order_id: str) -> PredictionResult | None:
        return self._predictions.get(order_id)
