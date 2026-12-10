"""Point d'entrée : uvicorn express_delivery.main:app"""
from express_delivery.api.app import create_app
from express_delivery.config import Settings
from express_delivery.infrastructure.monitoring.factory import build_monitoring
from express_delivery.infrastructure.monitoring.json_logging import configure_logging


def build_application():
    settings = Settings.from_env()
    monitoring = build_monitoring(settings)
    configure_logging(settings, monitoring.tracer.current_ids)
    application = create_app(settings, metrics=monitoring.metrics, tracer=monitoring.tracer)
    monitoring.instrument_app(application)
    return application


app = build_application()
