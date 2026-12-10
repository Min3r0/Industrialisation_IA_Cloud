"""Profil de référence, calcul de dérive et surveillance (ADR-0017)."""

import numpy as np
import pandas as pd
import pytest

from express_delivery.abstractions.drift_reporter import DriftReporter
from express_delivery.domain.drift_report import LEVEL_DRIFT, LEVEL_STABLE
from express_delivery.domain.features import FEATURE_COLUMNS, TARGET_COLUMN
from express_delivery.domain.order_translation import ErpOrderTranslator
from express_delivery.domain.reference_profile import ReferenceProfile
from express_delivery.infrastructure.memory.order_repository import InMemoryOrderRepository
from express_delivery.ml.dataset import clean_orders_data, generate_orders_dataset
from express_delivery.ml.drift import DriftCalculator, classify, population_stability_index
from express_delivery.ml.drift_monitor import DriftMonitor, DriftPolicy
from express_delivery.ml.profile_builder import ReferenceProfileBuilder
from tests.test_retraining import TODAY, recent_records


@pytest.fixture(scope="module")
def data() -> pd.DataFrame:
    return clean_orders_data(generate_orders_dataset(n_rows=3000))


@pytest.fixture(scope="module")
def profile(data) -> ReferenceProfile:
    return ReferenceProfileBuilder().build(data[list(FEATURE_COLUMNS)], data[TARGET_COLUMN])


def test_profile_covers_every_feature_and_roundtrips_json(profile):
    assert set(profile.features) == set(FEATURE_COLUMNS) and profile.rows == 3000
    assert 0 < profile.positive_rate < 1
    assert ReferenceProfile.from_dict(profile.to_dict()) == profile


def test_empty_training_set_is_rejected():
    with pytest.raises(ValueError):
        ReferenceProfileBuilder().build(pd.DataFrame(columns=list(FEATURE_COLUMNS)), pd.Series(dtype=int))


def test_same_distribution_is_stable(profile, data):
    sample = data[list(FEATURE_COLUMNS)].sample(1000, random_state=1)
    results = DriftCalculator().compare(profile, sample)
    assert {item.level for item in results} == {LEVEL_STABLE}


def test_shifted_feature_is_flagged_as_drift(profile, data):
    sample = data[list(FEATURE_COLUMNS)].sample(1000, random_state=1).copy()
    sample["distance_km"] = sample["distance_km"] + 40
    results = {item.feature: item for item in DriftCalculator().compare(profile, sample)}
    assert results["distance_km"].level == LEVEL_DRIFT and results["distance_km"].ks > 0.5
    assert results["hour"].level == LEVEL_STABLE


def test_unseen_category_counts_as_drift(profile, data):
    sample = data[list(FEATURE_COLUMNS)].sample(500, random_state=2).copy()
    sample["weather"] = "tempete_de_sable"
    results = {item.feature: item for item in DriftCalculator().compare(profile, sample)}
    assert results["weather"].level == LEVEL_DRIFT


def test_missing_column_raises(profile, data):
    with pytest.raises(ValueError):
        DriftCalculator().compare(profile, data[list(FEATURE_COLUMNS)].drop(columns=["weather"]))


def test_psi_is_zero_for_identical_and_classification_thresholds():
    shares = {"a": 0.5, "b": 0.5}
    assert population_stability_index(shares, shares) == pytest.approx(0.0)
    assert (classify(0.05), classify(0.10), classify(0.25), classify(0.26)) == (
        "stable", "watch", "watch", "drift")
    assert not np.isnan(population_stability_index({"a": 1.0}, {"b": 1.0}))


class CollectingReporter(DriftReporter):
    def __init__(self):
        self.reports = []

    def report(self, report):
        self.reports.append(report)


def _monitor(repository, profile, reporter, min_orders=500):
    return DriftMonitor(
        repository, lambda _version: profile, ErpOrderTranslator(), [reporter],
        policy=DriftPolicy(window_days=30, min_orders=min_orders), today=lambda: TODAY,
    )


def test_monitor_reports_to_every_destination(profile):
    reporter = CollectingReporter()
    report = _monitor(InMemoryOrderRepository(recent_records(600)), profile, reporter).run("v1")
    assert report is not None and reporter.reports == [report]
    assert report.model_version == "v1" and report.sample_size == 600
    assert {item.feature for item in report.features} == set(FEATURE_COLUMNS)


def test_monitor_skips_when_too_few_orders(profile):
    reporter = CollectingReporter()
    assert _monitor(InMemoryOrderRepository(recent_records(50)), profile, reporter).run("v1") is None
    assert not reporter.reports


def test_monitor_skips_without_reference_profile():
    reporter = CollectingReporter()
    monitor = DriftMonitor(
        InMemoryOrderRepository(recent_records(600)), lambda _v: None, ErpOrderTranslator(), [reporter],
        today=lambda: TODAY,
    )
    assert monitor.run("old-version") is None and not reporter.reports


def test_monitor_rejects_invalid_settings(profile):
    with pytest.raises(ValueError):
        _monitor(InMemoryOrderRepository([]), profile, CollectingReporter(), min_orders=0)


def test_log_and_prometheus_reporters(profile):
    pytest.importorskip("prometheus_client")
    from prometheus_client import generate_latest

    from express_delivery.infrastructure.monitoring.drift_reporters import (
        LogDriftReporter,
        PrometheusDriftReporter,
    )

    prometheus = PrometheusDriftReporter()
    report = DriftMonitor(
        InMemoryOrderRepository(recent_records(600)), lambda _v: profile, ErpOrderTranslator(),
        [LogDriftReporter(), prometheus], policy=DriftPolicy(window_days=30), today=lambda: TODAY,
    ).run("v1")
    text = generate_latest(prometheus.registry).decode()
    for series in ("model_drift_psi", "model_drift_sample_size", "orders_rejected_ratio",
                   "model_drift_last_run_timestamp_seconds"):
        assert series in text
    assert report is not None
