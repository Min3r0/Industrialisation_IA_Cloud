"""Profil de référence d'un modèle : distribution des variables du jeu d'entraînement (ADR-0017).

Écrit à l'entraînement à côté du modèle (`reference_profile.json`), il sert de point de
comparaison pour détecter une dérive des données. Objets purs : aucun calcul statistique ici.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

KIND_CONTINUOUS = "continuous"  # tranches délimitées par des déciles
KIND_DISCRETE = "discrete"  # une part par valeur (catégories, indicateurs, jours, heures)


@dataclass(frozen=True)
class FeatureReference:
    """Distribution de référence d'une variable.

    `shares` associe chaque tranche (continue) ou chaque valeur (discrète) à sa part du jeu.
    `edges` n'existe que pour une variable continue : bornes hautes incluses des tranches.
    """

    name: str
    kind: str
    shares: Mapping[str, float]
    edges: tuple[float, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Forme JSON publiée avec le modèle."""
        return {"name": self.name, "kind": self.kind, "shares": dict(self.shares), "edges": list(self.edges)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "FeatureReference":
        """Relit la forme JSON produite par `to_dict`."""
        return cls(data["name"], data["kind"], dict(data["shares"]), tuple(data.get("edges", ())))


@dataclass(frozen=True)
class ReferenceProfile:
    """Distribution du jeu d'entraînement, publiée avec le modèle (ADR-0017)."""

    rows: int
    positive_rate: float  # part de « oui » de l'étiquette d'entraînement
    features: Mapping[str, FeatureReference] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Forme JSON publiée dans `reference_profile.json`."""
        return {
            "rows": self.rows,
            "positive_rate": self.positive_rate,
            "features": {name: ref.to_dict() for name, ref in self.features.items()},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ReferenceProfile":
        """Relit la forme JSON produite par `to_dict`."""
        return cls(
            rows=int(data["rows"]),
            positive_rate=float(data["positive_rate"]),
            features={name: FeatureReference.from_dict(ref) for name, ref in data["features"].items()},
        )
