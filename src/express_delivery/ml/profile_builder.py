"""Construction du profil de référence à partir du jeu d'entraînement (ADR-0017)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from express_delivery.domain.features import CATEGORICAL_FEATURES, FEATURE_COLUMNS
from express_delivery.domain.reference_profile import (
    KIND_CONTINUOUS,
    KIND_DISCRETE,
    FeatureReference,
    ReferenceProfile,
)
from express_delivery.ml.drift import DISCRETE_MAX_DISTINCT, distribution

DECILES = np.linspace(0.1, 0.9, 9)


class ReferenceProfileBuilder:
    """Seule responsabilité : résumer la distribution des variables et de l'étiquette."""

    def build(self, features: pd.DataFrame, target: pd.Series) -> ReferenceProfile:
        """Lève ValueError si le jeu est vide."""
        if features.empty:
            raise ValueError("Profil de référence impossible : jeu d'entraînement vide.")
        return ReferenceProfile(
            rows=len(features),
            positive_rate=float(target.mean()),
            features={name: self._describe(name, features[name]) for name in FEATURE_COLUMNS},
        )

    @staticmethod
    def _describe(name: str, series: pd.Series) -> FeatureReference:
        values = series.dropna()
        if name not in CATEGORICAL_FEATURES and values.nunique() > DISCRETE_MAX_DISTINCT:
            edges = tuple(float(edge) for edge in np.unique(values.quantile(DECILES).to_numpy()))
            if edges:
                return FeatureReference(name, KIND_CONTINUOUS, distribution(KIND_CONTINUOUS, values, edges), edges)
        return FeatureReference(name, KIND_DISCRETE, distribution(KIND_DISCRETE, values))
