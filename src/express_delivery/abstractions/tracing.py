"""Port de traçage (ADR-0015).

Les services et le middleware ne connaissent que ce port : l'outil de trace (OpenTelemetry
aujourd'hui) se remplace sans toucher au code métier, comme `ExperimentTracker` (ADR-0007).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import contextmanager
from typing import ContextManager, Iterator, Mapping, Protocol

AttributeValue = str | int | float | bool


class SpanHandle(Protocol):
    """Ce que le code métier peut faire d'un span ouvert."""

    def set_attribute(self, key: str, value: AttributeValue) -> None:
        """Ajoute un attribut au span (jamais de donnée personnelle, ADR-0015)."""


class Tracer(ABC):
    """Port de traçage distribué (OpenTelemetry ou traceur nul : ADR-0015)."""

    @abstractmethod
    def span(
        self, name: str, attributes: Mapping[str, AttributeValue] | None = None
    ) -> ContextManager[SpanHandle]:
        """Ouvre un span enfant du span courant ; il se ferme à la sortie du `with`."""

    @abstractmethod
    def current_ids(self) -> tuple[str | None, str | None]:
        """(trace_id, span_id) du span courant en hexadécimal, (None, None) hors trace."""


class _NullSpan:
    def set_attribute(self, key: str, value: AttributeValue) -> None:
        """Ne fait rien."""


class NullTracer(Tracer):
    """Objet nul : tests et exécutions sans traces (ADR-0015)."""

    @contextmanager
    def span(
        self, name: str, attributes: Mapping[str, AttributeValue] | None = None
    ) -> Iterator[SpanHandle]:
        yield _NullSpan()

    def current_ids(self) -> tuple[str | None, str | None]:
        return None, None
