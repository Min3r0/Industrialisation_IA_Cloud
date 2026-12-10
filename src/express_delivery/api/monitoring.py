"""Middleware d'observabilité : une mesure et un événement de journal par requête (ADR-0014, ADR-0016).

Middleware ASGI pur (pas de `BaseHTTPMiddleware`) : il n'ajoute aucune route, donc le contrat
OpenAPI ne change pas. Il ne connaît que le port `MetricsRecorder` et le journal standard.
"""
from __future__ import annotations

import logging
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from express_delivery.abstractions.metrics_recorder import MetricsRecorder

access_logger = logging.getLogger("express_delivery.access")

UNMATCHED_ROUTE = "unmatched"  # chemin inconnu (404) : jamais le chemin réel, pour limiter la cardinalité
_HEALTH_PREFIX = "/health"
_REFUSALS = {401, 403, 429}  # événements d'audit : qui a tenté quoi (ADR-0016)
_RATE_LIMITED = 429


def _log_level(status: int, is_probe: bool) -> int:
    if status >= 500:
        return logging.ERROR
    if status in _REFUSALS:
        return logging.WARNING
    return logging.DEBUG if is_probe else logging.INFO


class RequestMonitoringMiddleware:
    """Middleware ASGI : mesure chaque requête et écrit un journal d'accès unique (ADR-0014, ADR-0016)."""

    def __init__(self, app: ASGIApp, metrics: MetricsRecorder) -> None:
        self._app = app
        self._metrics = metrics

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        started = time.perf_counter()
        status = 500  # valeur conservée si une exception non gérée traverse le middleware

        async def send_wrapper(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self._app(scope, receive, send_wrapper)
        finally:
            self._observe(scope, status, time.perf_counter() - started)

    def _observe(self, scope: Scope, status: int, seconds: float) -> None:
        method = scope["method"]
        route = getattr(scope.get("route"), "path", None) or UNMATCHED_ROUTE
        is_probe = route.startswith(_HEALTH_PREFIX)
        if not is_probe:  # les sondes de l'orchestrateur ne comptent pas dans les SLI des utilisateurs
            self._metrics.record_request(method, route, status, seconds)
            if status == _RATE_LIMITED:
                self._metrics.record_rate_limited()
        access_logger.log(
            _log_level(status, is_probe),
            "Requête terminée",
            extra={
                "method": method,
                "route": route,
                "status": status,
                "duration_ms": round(seconds * 1000, 3),
                "key_id": scope.get("state", {}).get("key_id"),
            },
        )
