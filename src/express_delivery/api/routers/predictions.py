"""Routes /v1/predictions : prédiction unitaire, par lot et relecture de l'historique."""
from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, Path

from express_delivery.abstractions.prediction_store import PredictionStore
from express_delivery.api.dependencies import get_order_service, get_prediction_service, get_prediction_store
from express_delivery.api.errors import ApiError
from express_delivery.api.schemas import (
    BatchPredictionRequest,
    BatchPredictionResponse,
    Error,
    OrderFeatures,
    Prediction,
)
from express_delivery.services.order_service import OrderService
from express_delivery.services.prediction_service import PredictionService

router = APIRouter(prefix="/v1/predictions", tags=["predictions"])


@router.post(
    "",
    operation_id="createPrediction",
    summary="Prédire l'éligibilité express d'une commande",
    response_model=Prediction,
    responses={
        422: {"model": Error, "description": "Commande invalide"},
        503: {"model": Error, "description": "Modèle indisponible"},
    },
)
def create_prediction(
    order: OrderFeatures,
    predictor: PredictionService = Depends(get_prediction_service),
    orders: OrderService = Depends(get_order_service),
) -> Prediction:
    """Prédiction synchrone : implémentation HTTP de la cellule 34 du notebook."""
    result = predictor.predict(orders.resolve_id(order.order_id), order.model_features())
    return Prediction(**asdict(result))


@router.post(
    "/batch",
    operation_id="createBatchPredictions",
    summary="Prédire un lot de commandes",
    response_model=BatchPredictionResponse,
    responses={422: {"model": Error, "description": "Lot invalide"}},
)
def create_batch_predictions(
    batch: BatchPredictionRequest,
    predictor: PredictionService = Depends(get_prediction_service),
    orders: OrderService = Depends(get_order_service),
) -> BatchPredictionResponse:
    """Prédiction d'un lot (cellule 46 du notebook) : un seul appel au modèle, ordre conservé."""
    results = predictor.predict_many(
        [(orders.resolve_id(order.order_id), order.model_features()) for order in batch.orders]
    )
    return BatchPredictionResponse(predictions=[Prediction(**asdict(r)) for r in results], count=len(results))


@router.get(
    "/{order_id}",
    operation_id="getPrediction",
    summary="Relire une prédiction déjà calculée",
    response_model=Prediction,
    responses={404: {"model": Error, "description": "Prédiction inconnue"}},
)
def get_prediction(
    order_id: str = Path(examples=["CMD-000001"]),
    history: PredictionStore = Depends(get_prediction_store),
) -> Prediction:
    """Dernière prédiction de la commande : l'historique rend la production observable (séance 7)."""
    result = history.get(order_id)
    if result is None:
        raise ApiError(404, "prediction_not_found", f"Aucune prédiction pour la commande : {order_id}")
    return Prediction(**asdict(result))
