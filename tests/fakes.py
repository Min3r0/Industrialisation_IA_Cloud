"""Doublures de test partagées."""
from __future__ import annotations

from express_delivery.abstractions.experiment_tracker import ExperimentTracker, TrainingRun
from express_delivery.abstractions.metrics_recorder import MetricsRecorder


class RecordingExperimentTracker(ExperimentTracker):
    """Garde les runs en mémoire pour vérifier ce que l'entraînement a tracé."""

    def __init__(self) -> None:
        self.runs: list[TrainingRun] = []

    def log_run(self, run: TrainingRun) -> str:
        self.runs.append(run)
        return f"run-{len(self.runs)}"


class RecordingMetricsRecorder(MetricsRecorder):
    """Mémorise les mesures reçues pour les vérifier dans les tests (ADR-0014)."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, str, int, float]] = []
        self.predictions: list[tuple[str, float, str]] = []
        self.rate_limited = 0
        self.model_info: list[tuple[str, float | None]] = []

    def record_request(self, method, route, status, seconds):
        self.requests.append((method, route, status, seconds))

    def record_prediction(self, decision, probability, model_version):
        self.predictions.append((decision, probability, model_version))

    def record_rate_limited(self):
        self.rate_limited += 1

    def set_model_info(self, model_version, reference_positive_rate):
        self.model_info.append((model_version, reference_positive_rate))
