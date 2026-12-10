"""Port de chargement des artefacts du modèle (ADR-0002)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from express_delivery.domain.models import ModelMetadata
from express_delivery.domain.reference_profile import ReferenceProfile


class ModelNotFoundError(Exception):
    """La version de modèle demandée est absente ou corrompue."""


@dataclass(frozen=True)
class LoadedModel:
    """Modèle chargé : l'estimateur et le manifeste qui le décrit."""

    estimator: Any  # objet exposant predict_proba (pipeline scikit-learn)
    metadata: ModelMetadata


class ModelRepository(ABC):
    """Port de publication et de chargement des versions du modèle (ADR-0002)."""

    @abstractmethod
    def exists(self, version: str) -> bool:
        """Indique si la version est déjà publiée (vérifié avant d'entraîner)."""

    @abstractmethod
    def load(self, version: str) -> LoadedModel:
        """Charge une version explicite du modèle. Lève ModelNotFoundError."""

    @abstractmethod
    def save(
        self, estimator: Any, metadata: ModelMetadata, reference_profile: ReferenceProfile | None = None
    ) -> None:
        """Publie une nouvelle version (immuable : refuse d'écraser une version existante).

        Le profil de référence (ADR-0017), s'il est fourni, est publié avec le modèle.
        """

    def load_reference_profile(self, version: str) -> ReferenceProfile | None:  # pylint: disable=unused-argument
        """Profil de référence de la version, None s'il n'a jamais été publié (versions antérieures).

        Lève ModelNotFoundError si le profil existe mais a été altéré.
        """
        return None
