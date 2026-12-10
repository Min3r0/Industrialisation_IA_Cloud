"""Port de l'historique des prédictions (GET /v1/predictions/{order_id}, contrat séance 5).

L'historique rend la production observable (séance 7) : on peut relire ce que le modèle
a répondu pour une commande, avec la version du modèle et l'instant de la prédiction.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from express_delivery.domain.models import PredictionResult


class PredictionStore(ABC):
    """Conserve la dernière prédiction de chaque commande."""

    @abstractmethod
    def save(self, prediction: PredictionResult) -> None:
        """Enregistre une prédiction. Une nouvelle prédiction du même order_id remplace l'ancienne."""

    @abstractmethod
    def get(self, order_id: str) -> PredictionResult | None:
        """Retourne la dernière prédiction de la commande, ou None si elle n'a jamais été prédite."""
