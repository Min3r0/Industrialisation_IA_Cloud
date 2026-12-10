"""Point d'entrée : uvicorn express_delivery.main:app"""
from express_delivery.api.app import create_app
from express_delivery.config import ObservabilitySettings, Settings
from express_delivery.infrastructure.monitoring.factory import build_monitoring
from express_delivery.infrastructure.monitoring.json_logging import configure_logging


def build_application():
    """Composition root du service : observabilité d'abord, puis l'application FastAPI."""
    observability = ObservabilitySettings.from_env()
    monitoring = build_monitoring(observability)
    configure_logging(observability, monitoring.tracer.current_ids)
    application = create_app(Settings.from_env(), metrics=monitoring.metrics, tracer=monitoring.tracer)
    monitoring.instrument_app(application)
    return application


app = build_application()
