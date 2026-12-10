"""Assemblage de la surveillance selon la configuration (ADR-0014, ADR-0015, ADR-0016).

Un paquet manquant (extra `monitoring` non installé) ne doit jamais empêcher l'API de démarrer :
on journalise un avertissement et on retombe sur les implémentations « nulles ».
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable

from fastapi import FastAPI

from express_delivery import SERVICE_NAME, __version__
from express_delivery.abstractions.metrics_recorder import MetricsRecorder, NullMetricsRecorder
from express_delivery.abstractions.tracing import NullTracer, Tracer
from express_delivery.config import ObservabilitySettings

logger = logging.getLogger(__name__)


def _no_instrumentation(_app: FastAPI) -> None:
    return None


@dataclass(frozen=True)
class Monitoring:
    """Objets d'observabilité assemblés pour un processus (API ou script)."""

    metrics: MetricsRecorder
    tracer: Tracer
    instrument_app: Callable[[FastAPI], None] = _no_instrumentation


def build_monitoring(settings: ObservabilitySettings) -> Monitoring:
    """Construit les recorders ; démarre le serveur de métriques si `METRICS_ENABLED`."""
    metrics = _build_metrics(settings)
    tracer, instrument = _build_tracing(settings)
    return Monitoring(metrics, tracer, instrument)


def _build_metrics(settings: ObservabilitySettings) -> MetricsRecorder:
    if not settings.metrics_enabled:
        return NullMetricsRecorder()
    try:
        # pylint: disable-next=import-outside-toplevel
        from express_delivery.infrastructure.monitoring.prometheus_metrics import (
            PrometheusMetricsRecorder, serve_metrics)

        recorder = PrometheusMetricsRecorder(__version__)
        serve_metrics(recorder.registry, settings.metrics_host, settings.metrics_port)
        return recorder
    except (ImportError, OSError) as error:
        logger.warning("Métriques désactivées : %s", error)
        return NullMetricsRecorder()


def _build_tracing(settings: ObservabilitySettings) -> tuple[Tracer, Callable[[FastAPI], None]]:
    if not settings.tracing_enabled:
        return NullTracer(), _no_instrumentation
    try:
        # pylint: disable-next=import-outside-toplevel
        from express_delivery.infrastructure.monitoring.otel_tracer import OpenTelemetryTracer

        tracer = OpenTelemetryTracer(SERVICE_NAME, __version__, settings.environment)
        return tracer, tracer.instrument_fastapi
    except ImportError as error:
        logger.warning("Traces désactivées : %s", error)
        return NullTracer(), _no_instrumentation
