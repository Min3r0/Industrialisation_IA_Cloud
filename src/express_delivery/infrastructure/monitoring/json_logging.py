"""Journaux JSON structurés et courts (ADR-0016).

Champs du cours #7 (date, service, version, niveau, trace, message) plus, pour une requête
HTTP, méthode, route, statut, durée et `key_id`. Jamais de clé d'API, de secret ni de donnée
personnelle. Bibliothèque standard uniquement : aucune dépendance de plus.
"""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Callable

from express_delivery import SERVICE_NAME, __version__
from express_delivery.config import ObservabilitySettings

TraceContext = Callable[[], tuple[str | None, str | None]]

# Champs transmis par `logger.info(..., extra={...})` et repris tels quels dans la ligne JSON
EXTRA_FIELDS = ("method", "route", "status", "duration_ms", "key_id")
_TEXT_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


def _no_trace() -> tuple[str | None, str | None]:
    return None, None


class JsonLogFormatter(logging.Formatter):
    """Seule responsabilité : sérialiser un enregistrement de journal en une ligne JSON."""

    def __init__(self, service: str, version: str, trace_context: TraceContext | None = None) -> None:
        super().__init__()
        self._service = service
        self._version = version
        self._trace_context = trace_context or _no_trace

    def format(self, record: logging.LogRecord) -> str:
        moment = datetime.fromtimestamp(record.created, tz=timezone.utc)
        payload: dict[str, object] = {
            "timestamp": moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z",
            "service": self._service,
            "version": self._version,
            "level": record.levelname,
            "message": record.getMessage(),
        }
        trace_id, span_id = self._trace_context()
        if trace_id:
            payload["trace_id"] = trace_id
            payload["span_id"] = span_id
        for field in EXTRA_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(settings: ObservabilitySettings, trace_context: TraceContext | None = None) -> None:
    """Configure le journal racine : niveau, format (JSON ou texte) et sortie standard.

    Appelée par les composition roots (main.py, scripts) à la place de `logging.basicConfig`.
    Idempotente : un second appel remplace le gestionnaire au lieu d'en empiler un autre.
    """
    handler = logging.StreamHandler(sys.stdout)
    if settings.log_format == "json":
        handler.setFormatter(JsonLogFormatter(SERVICE_NAME, __version__, trace_context))
    else:
        handler.setFormatter(logging.Formatter(_TEXT_FORMAT))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(settings.log_level)
    _align_uvicorn_loggers()


def _align_uvicorn_loggers() -> None:
    """uvicorn pose ses propres gestionnaires texte : on les laisse écrire dans le journal racine.

    Son journal d'accès est coupé : le middleware écrit déjà un événement par requête (ADR-0016).
    """
    for name in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False
