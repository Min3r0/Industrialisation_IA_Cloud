"""Métriques, journal d'accès et instrumentation de l'API (ADR-0014, ADR-0016)."""
import json
import logging

import pytest
from fastapi.testclient import TestClient

from express_delivery.api.app import create_app
from express_delivery.infrastructure.memory.order_store import InMemoryOrderStore
from tests.conftest import EASY_ORDER, _settings
from tests.fakes import RecordingMetricsRecorder
from tests.test_api_security import API_KEYS, KEYS


def _client(models_dir, tmp_path, metrics, **overrides) -> TestClient:
    app = create_app(_settings(models_dir, tmp_path, **overrides), order_store=InMemoryOrderStore(), metrics=metrics)
    return TestClient(app)


def test_route_template_is_the_label_not_the_raw_path(models_dir, tmp_path):
    metrics = RecordingMetricsRecorder()
    with _client(models_dir, tmp_path, metrics) as client:
        client.get("/v1/orders/unknown-id-123")
    methods_routes = {(m, r) for m, r, _s, _t in metrics.requests}
    assert ("GET", "/v1/orders/{order_id}") in methods_routes
    assert all("unknown-id-123" not in route for _m, route, _s, _t in metrics.requests)


def test_unmatched_path_uses_a_single_label(models_dir, tmp_path):
    metrics = RecordingMetricsRecorder()
    with _client(models_dir, tmp_path, metrics) as client:
        client.get("/does/not/exist")
    assert metrics.requests[-1][1:3] == ("unmatched", 404)


def test_health_probes_are_not_counted(models_dir, tmp_path):
    metrics = RecordingMetricsRecorder()
    with _client(models_dir, tmp_path, metrics) as client:
        client.get("/health")
        client.get("/health/ready")
    assert metrics.requests == []


def test_prediction_is_recorded_with_model_version(models_dir, tmp_path):
    metrics = RecordingMetricsRecorder()
    with _client(models_dir, tmp_path, metrics) as client:
        assert client.post("/v1/predictions", json=EASY_ORDER).status_code == 200
    assert len(metrics.predictions) == 1
    decision, probability, version = metrics.predictions[0]
    assert decision in {"oui", "non"}
    assert 0.0 <= probability <= 1.0 and version == "1.0.0"
    assert metrics.model_info and metrics.model_info[0][0] == "1.0.0"


def test_rate_limit_is_counted(models_dir, tmp_path):
    metrics = RecordingMetricsRecorder()
    with _client(models_dir, tmp_path, metrics, rate_limit_per_minute=1) as client:
        statuses = [client.post("/v1/predictions", json=EASY_ORDER).status_code for _ in range(3)]
    assert 429 in statuses and metrics.rate_limited >= 1


def test_access_log_has_level_by_status_and_no_secret(models_dir, tmp_path, caplog):
    metrics = RecordingMetricsRecorder()
    with caplog.at_level(logging.INFO, logger="express_delivery.access"):
        with _client(models_dir, tmp_path, metrics, auth_enabled=True, api_keys=API_KEYS) as client:
            client.post("/v1/predictions", json=EASY_ORDER, headers={"X-API-Key": KEYS["user"]})
            client.post("/v1/predictions", json=EASY_ORDER, headers={"X-API-Key": "sk_wrong_value"})
    records = [r for r in caplog.records if r.name == "express_delivery.access"]
    by_status = {r.status: r for r in records}
    assert by_status[200].levelno == logging.INFO and by_status[200].key_id == "front"
    assert by_status[401].levelno == logging.WARNING
    assert all(KEYS["user"] not in r.getMessage() and "sk_wrong_value" not in r.getMessage() for r in records)


def test_json_formatter_emits_required_fields():
    from express_delivery.infrastructure.monitoring.json_logging import JsonLogFormatter

    formatter = JsonLogFormatter("svc", "9.9", lambda: ("t" * 32, "s" * 16))
    record = logging.LogRecord("x", logging.WARNING, __file__, 1, "bonjour %s", ("monde",), None)
    record.status = 429
    payload = json.loads(formatter.format(record))
    assert payload["service"] == "svc" and payload["level"] == "WARNING"
    assert payload["message"] == "bonjour monde" and payload["status"] == 429
    assert payload["trace_id"] == "t" * 32 and payload["timestamp"].endswith("Z")


def test_prometheus_adapter_exposes_expected_series():
    pytest.importorskip("prometheus_client")
    from prometheus_client import generate_latest

    from express_delivery.infrastructure.monitoring.prometheus_metrics import PrometheusMetricsRecorder

    recorder = PrometheusMetricsRecorder("1.2.3")
    recorder.record_request("GET", "/v1/orders/{order_id}", 200, 0.12)
    recorder.record_prediction("oui", 0.8, "1.0.0")
    recorder.record_rate_limited()
    recorder.set_model_info("1.0.0", 0.4)
    text = generate_latest(recorder.registry).decode()
    for series in ("http_requests_total", "http_request_duration_seconds_bucket", "predictions_total",
                   "prediction_probability_bucket", "rate_limited_total", "model_info",
                   "model_reference_positive_rate"):
        assert series in text
    assert 'route="/v1/orders/{order_id}"' in text
