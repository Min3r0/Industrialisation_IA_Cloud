"""Métriques Prometheus (ADR-0014).

`prometheus-client` n'est importé qu'à la construction (extra `monitoring`) : l'API n'en a
pas besoin tant que `METRICS_ENABLED` est faux. Chaque recorder possède son propre registre :
pas d'état global partagé entre tests ni entre instances.
"""
from __future__ import annotations

import logging

from express_delivery.abstractions.metrics_recorder import MetricsRecorder

logger = logging.getLogger(__name__)

# 0,2 s figure parmi les seaux parce que le SLO de latence est de 200 ms (ADR-0014)
DURATION_BUCKETS = (0.05, 0.1, 0.2, 0.5, 1.0, 2.0)
PROBABILITY_BUCKETS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)


class PrometheusMetricsRecorder(MetricsRecorder):
    """Métriques Prometheus dans un registre dédié, exposé sur le port interne (ADR-0014)."""

    def __init__(self, app_version: str, registry=None) -> None:
        # pylint: disable-next=import-outside-toplevel
        from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

        self._app_version = app_version
        self.registry = registry or CollectorRegistry()
        self._requests = Counter(
            "http_requests_total", "Requêtes HTTP terminées",
            ["method", "route", "status", "app_version"], registry=self.registry)
        self._duration = Histogram(
            "http_request_duration_seconds", "Durée des requêtes HTTP",
            ["method", "route", "app_version"], buckets=DURATION_BUCKETS, registry=self.registry)
        self._predictions = Counter(
            "predictions_total", "Prédictions rendues", ["decision", "model_version"], registry=self.registry)
        self._probability = Histogram(
            "prediction_probability", "Probabilité d'éligibilité rendue",
            ["model_version"], buckets=PROBABILITY_BUCKETS, registry=self.registry)
        self._rate_limited = Counter(
            "rate_limited_total", "Requêtes refusées par la limitation de débit", registry=self.registry)
        self._model_info = Gauge(
            "model_info", "Version du modèle servie", ["model_version", "app_version"], registry=self.registry)
        self._reference_rate = Gauge(
            "model_reference_positive_rate", "Taux de « oui » du jeu d'entraînement",
            ["model_version"], registry=self.registry)

    def record_request(self, method: str, route: str, status: int, seconds: float) -> None:
        self._requests.labels(method, route, str(status), self._app_version).inc()
        self._duration.labels(method, route, self._app_version).observe(seconds)

    def record_prediction(self, decision: str, probability: float, model_version: str) -> None:
        self._predictions.labels(decision, model_version).inc()
        self._probability.labels(model_version).observe(probability)

    def record_rate_limited(self) -> None:
        self._rate_limited.inc()

    def set_model_info(self, model_version: str, reference_positive_rate: float | None) -> None:
        self._model_info.labels(model_version, self._app_version).set(1)
        if reference_positive_rate is not None:
            self._reference_rate.labels(model_version).set(reference_positive_rate)


def serve_metrics(registry, host: str, port: int) -> None:
    """Expose le registre sur `host:port` dans un fil séparé, hors de l'API publique (ADR-0014).

    Le port n'est jamais publié par l'ingress ni par docker-compose : seul Prometheus
    l'atteint, sur le réseau privé. Aucune route n'est ajoutée au contrat OpenAPI.
    """
    # pylint: disable-next=import-outside-toplevel
    from prometheus_client import start_http_server

    start_http_server(port, addr=host, registry=registry)
    logger.info("Métriques exposées sur %s:%d", host, port)
