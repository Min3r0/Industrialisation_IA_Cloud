"""Opérations des séances 3 et 5 du contrat : model card, prédiction par lot, historique."""
from datetime import datetime, timezone

from express_delivery.domain.models import PredictionResult
from express_delivery.infrastructure.memory.prediction_store import InMemoryPredictionStore
from express_delivery.infrastructure.sqlite.prediction_store import SqlitePredictionStore
from tests.conftest import EASY_ORDER, HARD_ORDER, VERSION


def test_model_card(client):
    body = client.get("/v1/model").json()
    assert body["model_version"] == VERSION and body["threshold"] == 0.5
    assert body["task"] == "binary classification" and body["target"] == "express_eligible"
    assert len(body["features"]) == 12 and "roc_auc" in body["metrics"]
    assert body["limitations"]


def test_model_card_without_model_returns_503(client_without_model):
    assert client_without_model.get("/v1/model").status_code == 503


def test_batch_keeps_order_and_counts(client):
    orders = [{**EASY_ORDER, "order_id": "CMD-A"}, {**HARD_ORDER, "order_id": "CMD-B"}, EASY_ORDER]
    response = client.post("/v1/predictions/batch", json={"orders": orders})
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 3
    assert [p["decision"] for p in body["predictions"]] == ["oui", "non", "oui"]
    assert body["predictions"][0]["order_id"] == "CMD-A" and body["predictions"][2]["order_id"].startswith("CMD-")


def test_batch_rejects_empty_or_invalid_lot(client):
    assert client.post("/v1/predictions/batch", json={"orders": []}).status_code == 422
    invalid = {**EASY_ORDER, "weather": "tempete"}
    response = client.post("/v1/predictions/batch", json={"orders": [EASY_ORDER, invalid]})
    assert response.status_code == 422 and response.json()["error"] == "validation_error"


def test_prediction_can_be_read_back(client):
    created = client.post("/v1/predictions", json={**EASY_ORDER, "order_id": "CMD-42"}).json()
    response = client.get("/v1/predictions/CMD-42")
    assert response.status_code == 200
    assert response.json() == created


def test_batch_predictions_are_recorded(client):
    client.post("/v1/predictions/batch", json={"orders": [{**HARD_ORDER, "order_id": "CMD-B1"}]})
    assert client.get("/v1/predictions/CMD-B1").json()["decision"] == "non"


def test_unknown_prediction_returns_404(client):
    response = client.get("/v1/predictions/CMD-INCONNUE")
    assert response.status_code == 404 and response.json()["error"] == "prediction_not_found"


def _result(order_id: str, decision: str) -> PredictionResult:
    return PredictionResult(order_id, decision == "oui", decision, 0.8 if decision == "oui" else 0.2,
                            "1.0.0", datetime(2026, 12, 10, tzinfo=timezone.utc), 1.5)


def test_sqlite_store_round_trip_and_replace(tmp_path):
    store = SqlitePredictionStore(tmp_path / "db" / "orders.db")
    store.save(_result("CMD-1", "oui"))
    store.save(_result("CMD-1", "non"))  # une nouvelle prédiction remplace l'ancienne
    assert store.get("CMD-1") == _result("CMD-1", "non")
    assert store.get("CMD-2") is None


def test_in_memory_store_round_trip():
    store = InMemoryPredictionStore()
    store.save(_result("CMD-1", "oui"))
    assert store.get("CMD-1") == _result("CMD-1", "oui") and store.get("CMD-2") is None
