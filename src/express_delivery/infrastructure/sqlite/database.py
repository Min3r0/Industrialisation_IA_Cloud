"""Accès partagé à la base SQLite locale (ADR-0001) : création du schéma et connexions.

Une connexion par opération : sûr avec les threads de FastAPI ; le mode WAL permet des
lectures pendant une écriture. Partagé par `SqliteOrderStore` et `SqlitePredictionStore`.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path


class SqliteDatabase:
    """Fichier SQLite dont le schéma est créé à l'ouverture (idempotent)."""

    def __init__(self, database_path: Path, schema: str) -> None:
        self._database_path = database_path
        self._database_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL;")
            connection.executescript(schema)

    def connect(self) -> sqlite3.Connection:
        """Nouvelle connexion ; à utiliser dans un `with` (transaction validée à la sortie)."""
        return sqlite3.connect(self._database_path, timeout=5.0)
