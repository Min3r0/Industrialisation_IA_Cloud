"""Traces OpenTelemetry (ADR-0015).

Les bibliothèques OpenTelemetry ne sont importées qu'à la construction (extra `monitoring`).
Configuration par les variables standard : OTEL_EXPORTER_OTLP_ENDPOINT, OTEL_TRACES_SAMPLER,
OTEL_TRACES_SAMPLER_ARG (échantillonnage), OTEL_SERVICE_NAME.
"""
from __future__ import annotations

import logging
from typing import ContextManager, Mapping

from express_delivery.abstractions.tracing import AttributeValue, SpanHandle, Tracer

logger = logging.getLogger(__name__)


class OpenTelemetryTracer(Tracer):
    """Traceur OpenTelemetry : export OTLP/HTTP vers Alloy puis Tempo (ADR-0015)."""

    def __init__(self, service_name: str, service_version: str, environment: str, exporter=None) -> None:
        """`exporter` : un exportateur de spans ; par défaut OTLP/HTTP vers OTEL_EXPORTER_OTLP_ENDPOINT."""
        # pylint: disable=import-outside-toplevel
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor

        self._provider = TracerProvider(resource=Resource.create({
            "service.name": service_name,
            "service.version": service_version,
            "deployment.environment": environment,
        }))
        if exporter is None:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            self._provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        else:
            self._provider.add_span_processor(SimpleSpanProcessor(exporter))
        self._tracer = self._provider.get_tracer(service_name, service_version)

    def span(
        self, name: str, attributes: Mapping[str, AttributeValue] | None = None
    ) -> ContextManager[SpanHandle]:
        return self._tracer.start_as_current_span(name, attributes=dict(attributes or {}))

    def current_ids(self) -> tuple[str | None, str | None]:
        # pylint: disable-next=import-outside-toplevel
        from opentelemetry import trace

        context = trace.get_current_span().get_span_context()
        if not context.is_valid:
            return None, None
        return f"{context.trace_id:032x}", f"{context.span_id:016x}"

    def instrument_fastapi(self, app) -> None:
        """Trace automatiquement chaque requête HTTP entrante ; les sondes de santé sont exclues."""
        # pylint: disable-next=import-outside-toplevel
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app, tracer_provider=self._provider, excluded_urls="health")

    def shutdown(self) -> None:
        """Envoie les spans en attente (fin de processus)."""
        self._provider.shutdown()
