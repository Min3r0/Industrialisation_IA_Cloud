"""Port d'enregistrement des métriques (ADR-0014).

Seul objet que connaissent le middleware HTTP et `PredictionService` : l'outil de collecte
(Prometheus aujourd'hui) se remplace sans toucher au code métier.
"""
from __future__ import annotations

from abc import ABC, abstractmethod


class MetricsRecorder(ABC):
    """Port d'enregistrement des métriques de l'API et du modèle (ADR-0014)."""

    @abstractmethod
    def record_request(self, method: str, route: str, status: int, seconds: float) -> None:
        """Une requête HTTP terminée. `route` est le modèle de route, jamais le chemin réel."""

    @abstractmethod
    def record_prediction(self, decision: str, probability: float, model_version: str) -> None:
        """Une prédiction rendue (« oui » / « non »)."""

    @abstractmethod
    def record_rate_limited(self) -> None:
        """Une requête refusée par la limitation de débit (429)."""

    @abstractmethod
    def set_model_info(self, model_version: str, reference_positive_rate: float | None) -> None:
        """Version servie et taux de « oui » du jeu d'entraînement (ADR-0017), s'il est connu."""


class NullMetricsRecorder(MetricsRecorder):
    """Objet nul : tests et exécutions sans surveillance (ADR-0014)."""

    def record_request(self, method: str, route: str, status: int, seconds: float) -> None:
        """Ne fait rien."""

    def record_prediction(self, decision: str, probability: float, model_version: str) -> None:
        """Ne fait rien."""

    def record_rate_limited(self) -> None:
        """Ne fait rien."""

    def set_model_info(self, model_version: str, reference_positive_rate: float | None) -> None:
        """Ne fait rien."""
