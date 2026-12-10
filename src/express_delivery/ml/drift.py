"""Calcul de dérive entre une distribution de référence et des données observées (ADR-0017).

PSI (Population Stability Index) pour toutes les variables ; écart de Kolmogorov-Smirnov
**sur les tranches du profil** (approximation par les déciles) pour les variables continues.
Aucune dépendance au-delà de numpy et pandas.
"""
from __future__ import annotations

import math
from typing import Mapping

import numpy as np
import pandas as pd

from express_delivery.domain.drift_report import LEVEL_DRIFT, LEVEL_STABLE, LEVEL_WATCH, FeatureDrift
from express_delivery.domain.reference_profile import (
    KIND_CONTINUOUS,
    KIND_DISCRETE,
    FeatureReference,
    ReferenceProfile,
)

DISCRETE_MAX_DISTINCT = 24  # au-delà, une variable numérique est découpée en déciles
PSI_FLOOR = 1e-4  # part minimale d'une tranche, pour éviter log(0)
PSI_WATCH = 0.10  # conventions usuelles : < 0,10 stable, 0,10 à 0,25 à surveiller, > 0,25 dérive
PSI_DRIFT = 0.25
UNSEEN_VALUE = "__autre__"  # valeur absente du jeu d'entraînement



def value_label(value: object) -> str:
    """Étiquette stable d'une valeur discrète : 1, 1.0 et True donnent la même clé."""
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def bin_label(index: int) -> str:
    """Nom de la tranche `index` d'une variable continue (ex. `bin3`)."""
    return f"bin{index}"


def distribution(
    kind: str, series: pd.Series, edges: tuple[float, ...] = (), known: set[str] | None = None
) -> dict[str, float]:
    """Part de chaque tranche (continue) ou valeur (discrète) dans `series` (valeurs absentes ignorées).

    Pour une variable discrète, les valeurs hors de `known` sont regroupées sous `UNSEEN_VALUE`.
    """
    values = series.dropna()
    if values.empty:
        return {}
    if kind == KIND_CONTINUOUS:
        indexes = np.searchsorted(np.asarray(edges, dtype=float), values.to_numpy(dtype=float), side="left")
        counts = np.bincount(indexes, minlength=len(edges) + 1)
        return {bin_label(i): float(count) / len(values) for i, count in enumerate(counts)}
    shares: dict[str, float] = {}
    for value, count in values.map(value_label).value_counts().items():
        key = value if known is None or value in known else UNSEEN_VALUE
        shares[key] = shares.get(key, 0.0) + float(count) / len(values)
    return shares


def population_stability_index(expected: Mapping[str, float], observed: Mapping[str, float]) -> float:
    """PSI = somme sur les tranches de (observé - attendu) x ln(observé / attendu)."""
    total = 0.0
    for key in set(expected) | set(observed):
        e = max(expected.get(key, 0.0), PSI_FLOOR)
        o = max(observed.get(key, 0.0), PSI_FLOOR)
        total += (o - e) * math.log(o / e)
    return total


def binned_ks(expected: Mapping[str, float], observed: Mapping[str, float]) -> float:
    """Écart maximal entre les deux distributions cumulées, évalué aux bornes des tranches."""
    gap = cumulative_expected = cumulative_observed = 0.0
    for index in range(len(expected)):
        key = bin_label(index)
        cumulative_expected += expected.get(key, 0.0)
        cumulative_observed += observed.get(key, 0.0)
        gap = max(gap, abs(cumulative_expected - cumulative_observed))
    return gap


def classify(psi: float) -> str:
    """Niveau de dérive selon le PSI : stable < 0,10 ≤ à surveiller ≤ 0,25 < dérive."""
    if psi > PSI_DRIFT:
        return LEVEL_DRIFT
    return LEVEL_WATCH if psi >= PSI_WATCH else LEVEL_STABLE


class DriftCalculator:
    """Seule responsabilité : comparer des données observées au profil de référence."""

    def compare(self, profile: ReferenceProfile, frame: pd.DataFrame) -> list[FeatureDrift]:
        """Lève ValueError si une variable du profil est absente des données."""
        results = []
        for name, reference in profile.features.items():
            if name not in frame.columns:
                raise ValueError(f"Variable {name!r} absente des données observées.")
            results.append(self._compare_feature(reference, frame[name]))
        return results

    @staticmethod
    def _compare_feature(reference: FeatureReference, series: pd.Series) -> FeatureDrift:
        known = set(reference.shares) if reference.kind == KIND_DISCRETE else None
        observed = distribution(reference.kind, series, reference.edges, known)
        psi = population_stability_index(reference.shares, observed)
        ks = binned_ks(reference.shares, observed) if reference.kind == KIND_CONTINUOUS else None
        return FeatureDrift(reference.name, round(psi, 6), None if ks is None else round(ks, 6), classify(psi))
