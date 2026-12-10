"""Implémentation SQLite de PredictionStore, dans la même base que les commandes (ADR-0001)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from express_delivery.abstractions.prediction_store import PredictionStore
from express_delivery.domain.models import PredictionResult
from express_delivery.infrastructure.sqlite.database import SqliteDatabase

_SCHEMA = """
CREATE TABLE IF NOT EXISTS predictions (
    order_id         TEXT PRIMARY KEY,
    express_eligible INTEGER NOT NULL,      -- 0 ou 1
    decision         TEXT NOT NULL,         -- oui / non
    probability      REAL NOT NULL,
    model_version    TEXT NOT NULL,
    predicted_at     TEXT NOT NULL,         -- ISO 8601 UTC
    latency_ms       REAL NOT NULL
);
"""
_COLUMNS = "order_id, express_eligible, decision, probability, model_version, predicted_at, latency_ms"


class SqlitePredictionStore(PredictionStore):
    """Dernière prédiction par commande, dans la table `predictions`."""

    def __init__(self, database_path: Path) -> None:
        self._database = SqliteDatabase(database_path, _SCHEMA)

    def save(self, prediction: PredictionResult) -> None:
        with self._database.connect() as connection:
            connection.execute(
                f"INSERT OR REPLACE INTO predictions ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    prediction.order_id,
                    int(prediction.express_eligible),
                    prediction.decision,
                    prediction.probability,
                    prediction.model_version,
                    prediction.predicted_at.isoformat(),
                    prediction.latency_ms,
                ),
            )

    def get(self, order_id: str) -> PredictionResult | None:
        with self._database.connect() as connection:
            row = connection.execute(
                f"SELECT {_COLUMNS} FROM predictions WHERE order_id = ?", (order_id,)
            ).fetchone()
        if row is None:
            return None
        return PredictionResult(
            order_id=row[0],
            express_eligible=bool(row[1]),
            decision=row[2],
            probability=row[3],
            model_version=row[4],
            predicted_at=datetime.fromisoformat(row[5]),
            latency_ms=row[6],
        )
