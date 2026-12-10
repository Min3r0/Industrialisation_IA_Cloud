"""Résultat d'une surveillance de dérive (ADR-0017) : objets purs, sans calcul."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

LEVEL_STABLE = "stable"
LEVEL_WATCH = "watch"
LEVEL_DRIFT = "drift"


@dataclass(frozen=True)
class FeatureDrift:
    """Dérive d'une variable : PSI, KS (variables continues) et niveau (stable, à surveiller, dérive)."""

    feature: str
    psi: float
    ks: float | None  # None pour une variable discrète
    level: str


@dataclass(frozen=True)
class DriftReport:
    """Résultat d'une analyse de dérive sur la fenêtre récente (ADR-0017)."""

    model_version: str
    generated_at: datetime
    sample_size: int  # commandes exploitables dans la fenêtre
    rejected_ratio: float  # part des commandes écartées à la traduction ERP → domaine
    features: tuple[FeatureDrift, ...]

    @property
    def worst_level(self) -> str:
        """Niveau le plus grave parmi les variables analysées."""
        levels = {item.level for item in self.features}
        for level in (LEVEL_DRIFT, LEVEL_WATCH):
            if level in levels:
                return level
        return LEVEL_STABLE
