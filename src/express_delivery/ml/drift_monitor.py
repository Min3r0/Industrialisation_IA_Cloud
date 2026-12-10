"""Surveillance de la dérive des données en production (ADR-0017).

Lit les commandes récentes de l'ERP, les traduit, les compare au profil de référence du
modèle servi, puis confie le rapport aux destinations. Aucune action automatique : la
décision de réentraîner reste humaine (ADR-0013). Pas de vérité terrain disponible
(ADR-0012) : on surveille les entrées et le taux de prédictions, pas l'exactitude.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Sequence

import pandas as pd

from express_delivery.abstractions.drift_reporter import DriftReporter
from express_delivery.abstractions.order_repository import OrderRepository
from express_delivery.domain.drift_report import DriftReport
from express_delivery.domain.order_record import OrderPeriod
from express_delivery.domain.order_translation import ErpOrderTranslator
from express_delivery.domain.order_validation import InvalidOrderError
from express_delivery.domain.reference_profile import ReferenceProfile
from express_delivery.ml.drift import DriftCalculator

logger = logging.getLogger(__name__)

ProfileLoader = Callable[[str], ReferenceProfile | None]


class DriftMonitor:
    """Seule responsabilité : produire et diffuser un rapport de dérive."""

    def __init__(
        self,
        repository: OrderRepository,
        load_profile: ProfileLoader,
        translator: ErpOrderTranslator,
        reporters: Sequence[DriftReporter],
        window_days: int = 7,
        min_orders: int = 500,
        today: Callable[[], date] = date.today,
        calculator: DriftCalculator | None = None,
    ) -> None:
        if window_days < 1 or min_orders < 1:
            raise ValueError("Fenêtre et minimum de commandes doivent être strictement positifs.")
        self._repository = repository
        self._load_profile = load_profile
        self._translator = translator
        self._reporters = list(reporters)
        self._window_days = window_days
        self._min_orders = min_orders
        self._today = today
        self._calculator = calculator or DriftCalculator()

    def run(self, model_version: str) -> DriftReport | None:
        """None si l'analyse n'est pas possible (pas de profil, trop peu de commandes).

        Lève OrderSourceError si la source de commandes est injoignable.
        """
        profile = self._load_profile(model_version)
        if profile is None:
            logger.warning("Aucun profil de référence pour %s : dérive non calculée.", model_version)
            return None

        today = self._today()
        period = OrderPeriod(today - timedelta(days=self._window_days), today + timedelta(days=1))
        records = self._repository.get_all(period)
        rows, rejected = [], 0
        for record in records:
            try:
                rows.append(self._translator.translate(record).as_row())
            except InvalidOrderError:
                rejected += 1
        if len(rows) < self._min_orders:
            logger.warning(
                "%d commande(s) exploitable(s) sur %d jours, minimum %d : dérive non calculée.",
                len(rows), self._window_days, self._min_orders,
            )
            return None

        report = DriftReport(
            model_version=model_version,
            generated_at=datetime.now(timezone.utc),
            sample_size=len(rows),
            rejected_ratio=rejected / len(records) if records else 0.0,
            features=tuple(self._calculator.compare(profile, pd.DataFrame(rows))),
        )
        for reporter in self._reporters:
            reporter.report(report)
        return report
