"""Implémentation « répertoire local versionné » de ModelRepository (ADR-0002).

Disposition sur disque :

    <models_dir>/<version>/model.joblib     pipeline scikit-learn sérialisée
    <models_dir>/<version>/manifest.json    métadonnées + empreintes SHA-256 du modèle et du profil
    <models_dir>/<version>/reference_profile.json   distribution du jeu d'entraînement (ADR-0017, facultatif)

joblib s'appuie sur pickle : charger un fichier modifié peut exécuter du code.
L'empreinte du manifeste est donc vérifiée avant tout chargement.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

import joblib
import sklearn

from express_delivery.abstractions.model_repository import (
    LoadedModel,
    ModelNotFoundError,
    ModelRepository,
)
from express_delivery.domain.models import ModelMetadata
from express_delivery.domain.reference_profile import ReferenceProfile

logger = logging.getLogger(__name__)

MODEL_FILENAME = "model.joblib"
MANIFEST_FILENAME = "manifest.json"
PROFILE_FILENAME = "reference_profile.json"
_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class FileModelRepository(ModelRepository):
    """Versions immuables dans `<models_dir>/<X.Y.Z>/`, contrôlées par empreinte SHA-256 (ADR-0002)."""

    def __init__(self, models_dir: Path) -> None:
        self._models_dir = models_dir

    def _version_dir(self, version: str) -> Path:
        if not _SEMVER.match(version):
            raise ModelNotFoundError(f"Version invalide (attendu X.Y.Z) : {version!r}")
        return self._models_dir / version

    def exists(self, version: str) -> bool:
        return self._version_dir(version).exists()

    def load(self, version: str) -> LoadedModel:
        version_dir = self._version_dir(version)
        model_path = version_dir / MODEL_FILENAME
        manifest_path = version_dir / MANIFEST_FILENAME
        if not model_path.is_file() or not manifest_path.is_file():
            raise ModelNotFoundError(f"Modèle {version} introuvable dans {version_dir}")

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if _sha256(model_path) != manifest.get("sha256"):
            raise ModelNotFoundError(f"Empreinte SHA-256 invalide pour le modèle {version}")

        metadata = ModelMetadata(
            model_version=manifest["model_version"],
            model_type=manifest["model_type"],
            target=manifest["target"],
            features=tuple(manifest["features"]),
            metrics=manifest["metrics"],
            trained_at=manifest["trained_at"],
            sklearn_version=manifest["sklearn_version"],
            mlflow_run_id=manifest.get("mlflow_run_id"),  # absent des manifestes antérieurs
        )
        if metadata.sklearn_version != sklearn.__version__:
            logger.warning(
                "Modèle entraîné avec scikit-learn %s, exécuté avec %s",
                metadata.sklearn_version,
                sklearn.__version__,
            )
        return LoadedModel(estimator=joblib.load(model_path), metadata=metadata)

    def load_reference_profile(self, version: str) -> ReferenceProfile | None:
        version_dir = self._version_dir(version)
        profile_path = version_dir / PROFILE_FILENAME
        manifest_path = version_dir / MANIFEST_FILENAME
        if not profile_path.is_file() or not manifest_path.is_file():
            return None  # versions publiées avant l'ADR-0017
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if _sha256(profile_path) != manifest.get("reference_profile_sha256"):
            raise ModelNotFoundError(f"Empreinte SHA-256 invalide pour le profil de référence {version}")
        return ReferenceProfile.from_dict(json.loads(profile_path.read_text(encoding="utf-8")))

    def save(
        self, estimator: Any, metadata: ModelMetadata, reference_profile: ReferenceProfile | None = None
    ) -> None:
        version_dir = self._version_dir(metadata.model_version)
        if self.exists(metadata.model_version):
            raise FileExistsError(
                f"La version {metadata.model_version} existe déjà : incrémentez MODEL_VERSION."
            )
        version_dir.mkdir(parents=True)
        model_path = version_dir / MODEL_FILENAME
        joblib.dump(estimator, model_path)

        manifest = asdict(metadata)
        manifest["features"] = list(metadata.features)
        manifest["sha256"] = _sha256(model_path)
        if reference_profile is not None:
            profile_path = version_dir / PROFILE_FILENAME
            profile_path.write_text(json.dumps(reference_profile.to_dict(), indent=2), encoding="utf-8")
            manifest["reference_profile_sha256"] = _sha256(profile_path)
        (version_dir / MANIFEST_FILENAME).write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
