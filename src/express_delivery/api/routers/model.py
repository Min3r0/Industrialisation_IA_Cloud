"""Route /v1/model : model card du modèle en service (cellule 55 du notebook)."""
from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends

from express_delivery.api.dependencies import get_prediction_service
from express_delivery.api.schemas import ModelCard
from express_delivery.services.prediction_service import PredictionService

router = APIRouter(prefix="/v1/model", tags=["model"])


@router.get(
    "",
    operation_id="getModelCard",
    summary="Métadonnées et métriques du modèle en service",
    response_model=ModelCard,
    response_model_exclude_none=True,
)
def get_model_card(predictor: PredictionService = Depends(get_prediction_service)) -> ModelCard:
    """Version, type, variables, seuil et métriques du modèle chargé ; 503 s'il ne l'est pas."""
    return ModelCard(**asdict(predictor.model_card()))
