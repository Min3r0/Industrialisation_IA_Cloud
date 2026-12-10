"""Port de publication d'un rapport de dérive (ADR-0017).

Le moniteur ne sait pas où part le rapport : journal, Prometheus, MLflow… Chaque
destination est un adaptateur indépendant (ouvert à l'extension, fermé à la modification).
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from express_delivery.domain.drift_report import DriftReport


class DriftReporter(ABC):
    """Port de diffusion d'un rapport de dérive (journal, Prometheus, MLflow : ADR-0017)."""

    @abstractmethod
    def report(self, report: DriftReport) -> None:
        """Publie le rapport. Ne doit pas lever : une destination en panne n'arrête pas les autres."""
