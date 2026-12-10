"""Destinations des rapports de dérive : journal, Prometheus, MLflow (ADR-0017)."""
from __future__ import annotations

import logging

from express_delivery.abstractions.drift_reporter import DriftReporter
from express_delivery.domain.drift_report import LEVEL_DRIFT, LEVEL_WATCH, DriftReport

logger = logging.getLogger(__name__)

MONITORING_EXPERIMENT = "livraison-express-monitoring"


class LogDriftReporter(DriftReporter):
    """Écrit le rapport dans le journal : WARNING dès qu'une variable est à surveiller."""

    def report(self, report: DriftReport) -> None:
        for item in report.features:
            level = logging.WARNING if item.level in (LEVEL_WATCH, LEVEL_DRIFT) else logging.INFO
            logger.log(level, "Dérive %s : PSI=%.4f KS=%s niveau=%s", item.feature, item.psi, item.ks, item.level)
        logger.info(
            "Surveillance %s : %d commandes, %.1f %% écartées, pire niveau %s.",
            report.model_version, report.sample_size, 100 * report.rejected_ratio, report.worst_level,
        )


class PrometheusDriftReporter(DriftReporter):
    """Jauges exposées par le script de surveillance (port distinct de celui de l'API)."""

    def __init__(self, registry=None) -> None:
        # pylint: disable-next=import-outside-toplevel
        from prometheus_client import CollectorRegistry, Gauge

        self.registry = registry or CollectorRegistry()
        labels = ["model_version", "feature"]
        self._psi = Gauge("model_drift_psi", "PSI par variable", labels, registry=self.registry)
        self._ks = Gauge("model_drift_ks", "Écart KS (tranches) par variable continue", labels, registry=self.registry)
        self._size = Gauge("model_drift_sample_size", "Commandes analysées", ["model_version"], registry=self.registry)
        self._rejected = Gauge(
            "orders_rejected_ratio", "Part des commandes écartées à la traduction", ["model_version"],
            registry=self.registry,
        )
        self._last_run = Gauge(
            "model_drift_last_run_timestamp_seconds", "Dernière analyse réussie", ["model_version"],
            registry=self.registry,
        )

    def report(self, report: DriftReport) -> None:
        version = report.model_version
        for item in report.features:
            self._psi.labels(version, item.feature).set(item.psi)
            if item.ks is not None:
                self._ks.labels(version, item.feature).set(item.ks)
        self._size.labels(version).set(report.sample_size)
        self._rejected.labels(version).set(report.rejected_ratio)
        self._last_run.labels(version).set(report.generated_at.timestamp())


class MlflowDriftReporter(DriftReporter):
    """Historise chaque analyse comme un run MLflow (expérience dédiée, ADR-0007)."""

    def __init__(self, tracking_uri: str) -> None:
        self._tracking_uri = tracking_uri

    def report(self, report: DriftReport) -> None:
        try:
            # pylint: disable-next=import-outside-toplevel
            import mlflow

            mlflow.set_tracking_uri(self._tracking_uri)
            mlflow.set_experiment(MONITORING_EXPERIMENT)
            with mlflow.start_run(run_name=f"drift-{report.model_version}-{report.generated_at:%Y%m%d}"):
                mlflow.set_tag("model_version", report.model_version)
                mlflow.set_tag("worst_level", report.worst_level)
                mlflow.log_metric("sample_size", report.sample_size)
                mlflow.log_metric("orders_rejected_ratio", report.rejected_ratio)
                for item in report.features:
                    mlflow.log_metric(f"psi_{item.feature}", item.psi)
                    if item.ks is not None:
                        mlflow.log_metric(f"ks_{item.feature}", item.ks)
        except Exception as error:  # pylint: disable=broad-exception-caught
            logger.error("Rapport MLflow non publié : %s", error)
