"""Model card du modèle en service (cellule 55 du notebook, GET /v1/model)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from express_delivery.domain.models import ModelMetadata

PROJECT = "eligibilite-livraison-express"
TASK = "binary classification"
LIMITATIONS = (
    "Entraîné sur un jeu synthétique (versions 1.x) ou sur une étiquette dérivée d'une règle métier "
    "ERP (versions 2.x, ADR-0012) : les métriques mesurent l'accord avec cette règle, pas la réalité.",
    "Aucune vérité terrain en production : la qualité est suivie par la dérive des entrées (ADR-0017).",
    "Valable pour les 12 variables du contrat ; une valeur hors des catégories connues est refusée (422).",
)


@dataclass(frozen=True)
class ModelCard:
    """Ce qu'un consommateur de l'API doit savoir du modèle avant de se fier à ses prédictions."""

    project: str
    model_version: str
    model_type: str
    task: str
    target: str
    threshold: float
    features: tuple[str, ...]
    metrics: Mapping[str, float]
    trained_at: str
    limitations: tuple[str, ...]

    @classmethod
    def from_metadata(cls, metadata: ModelMetadata, threshold: float) -> "ModelCard":
        """Construit la model card à partir du manifeste publié (ADR-0002) et du seuil de décision."""
        return cls(
            project=PROJECT,
            model_version=metadata.model_version,
            model_type=metadata.model_type,
            task=TASK,
            target=metadata.target,
            threshold=threshold,
            features=tuple(metadata.features),
            metrics=dict(metadata.metrics),
            trained_at=metadata.trained_at,
            limitations=LIMITATIONS,
        )
