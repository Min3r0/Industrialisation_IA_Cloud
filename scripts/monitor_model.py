"""Surveille la dérive des données du modèle servi (ADR-0017).

Composition root de la surveillance : choisit la source (MongoDB, lecture seule), le modèle
et les destinations du rapport. La logique vit dans `ml/drift_monitor.py`.

Usage :
    MONGO_URI=mongodb://localhost:27017 MODEL_VERSION=erp-20261201 python scripts/monitor_model.py
    ... python scripts/monitor_model.py --every-hours 24 --metrics-port 9101 --tracking
    Options : --window-days 7 --min-orders 500 --models-dir artifacts/models

Code de sortie : 0 si analysé ou sauté (raison journalisée), 1 si la source ou la configuration échoue.
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

from express_delivery.abstractions.drift_reporter import DriftReporter
from express_delivery.abstractions.order_repository import OrderSourceError
from express_delivery.config import MongoSettings, ObservabilitySettings, Settings, TrainingSettings
from express_delivery.domain.order_translation import ErpOrderTranslator
from express_delivery.infrastructure.filesystem.model_repository import FileModelRepository
from express_delivery.infrastructure.mongo.connection import open_mongo_order_repository
from express_delivery.infrastructure.monitoring.drift_reporters import (
    LogDriftReporter,
    MlflowDriftReporter,
    PrometheusDriftReporter,
)
from express_delivery.ml.drift_monitor import DriftMonitor, DriftPolicy
from express_delivery.infrastructure.monitoring.json_logging import configure_logging

logger = logging.getLogger("monitor_model")


def build_reporters(settings: TrainingSettings, args: argparse.Namespace) -> list[DriftReporter]:
    """Journal toujours ; MLflow avec --tracking ; jauges Prometheus avec --metrics-port."""
    reporters: list[DriftReporter] = [LogDriftReporter()]
    if args.tracking:
        reporters.append(MlflowDriftReporter(settings.mlflow_tracking_uri))
    if args.metrics_port:
        # pylint: disable-next=import-outside-toplevel
        from prometheus_client import start_http_server

        prometheus = PrometheusDriftReporter()
        start_http_server(args.metrics_port, addr=args.metrics_host, registry=prometheus.registry)
        logger.info("Jauges de dérive exposées sur %s:%d.", args.metrics_host, args.metrics_port)
        reporters.append(prometheus)
    return reporters


def run_once(monitor: DriftMonitor, version: str) -> int:
    """Une analyse de dérive. Retourne le code de sortie du processus."""
    try:
        report = monitor.run(version)
    except (ValueError, OrderSourceError) as error:
        logger.error("Surveillance impossible : %s", error)
        return 1
    if report is not None:
        logger.info("Analyse terminée : pire niveau %s.", report.worst_level)
    return 0


def main() -> int:
    """Point d'entrée : une analyse, ou une boucle planifiée si --every-hours est donné."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models-dir", type=Path, default=Path("artifacts/models"))
    parser.add_argument("--window-days", type=int, default=7)
    parser.add_argument("--min-orders", type=int, default=500)
    parser.add_argument("--tracking", action="store_true", help="historise chaque analyse dans MLflow")
    parser.add_argument("--metrics-port", type=int, default=0, help="expose les jauges Prometheus (0 = non)")
    parser.add_argument("--metrics-host", default="127.0.0.1")
    parser.add_argument("--every-hours", type=float, help="répète l'analyse toutes les N heures")
    args = parser.parse_args()
    configure_logging(ObservabilitySettings.from_env())
    if args.every_hours is not None and args.every_hours <= 0:
        logger.error("--every-hours doit être strictement positif.")
        return 1

    try:
        model_version = Settings.from_env().model_version
        models = FileModelRepository(args.models_dir)
        reporters = build_reporters(TrainingSettings.from_env(), args)
        with open_mongo_order_repository(MongoSettings.from_env()) as repository:
            monitor = DriftMonitor(
                repository, models.load_reference_profile, ErpOrderTranslator(), reporters,
                policy=DriftPolicy(window_days=args.window_days, min_orders=args.min_orders),
            )
            while True:
                code = run_once(monitor, model_version)
                if args.every_hours is None:
                    return code
                time.sleep(args.every_hours * 3600)
    except (ValueError, OSError, ImportError) as error:
        logger.error("Configuration invalide : %s", error)
        return 1


if __name__ == "__main__":
    sys.exit(main())
