"""Accès aux services depuis les routes (injection de dépendances FastAPI)."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from express_delivery.abstractions.order_store import OrderStore
from express_delivery.abstractions.prediction_store import PredictionStore
from express_delivery.abstractions.rate_limiter import RateLimiter
from express_delivery.api.errors import ApiError
from express_delivery.services.auth_service import AuthService
from express_delivery.services.order_service import OrderService
from express_delivery.services.prediction_service import PredictionService


@dataclass
class Container:
    """Services assemblés au démarrage (composition root : voir app.create_app)."""

    order_store: OrderStore
    order_service: OrderService
    prediction_service: PredictionService | None  # None si le modèle n'a pas pu être chargé
    rate_limiter: RateLimiter
    prediction_store: PredictionStore
    auth_service: AuthService | None = None  # None = authentification désactivée (dev)


def get_container(request: Request) -> Container:
    """Services assemblés au démarrage de l'application."""
    return request.app.state.container


def get_order_service(request: Request) -> OrderService:
    """Cas d'usage des commandes."""
    return get_container(request).order_service


def get_prediction_service(request: Request) -> PredictionService:
    """Cas d'usage des prédictions ; 503 si le modèle n'a pas pu être chargé."""
    service = get_container(request).prediction_service
    if service is None:
        raise ApiError(503, "model_unavailable", "Le modèle n'est pas chargé.")
    return service


def get_prediction_store(request: Request) -> PredictionStore:
    """Historique des prédictions : consultable même si le modèle n'est pas chargé."""
    return get_container(request).prediction_store
