"""Le code doit respecter openapi.yml pour toutes les opérations livrées (x-session <= SESSION)."""
from pathlib import Path

import pytest
import yaml

SESSION = 8  # dernière séance du cours : toutes les opérations du contrat sont attendues
# Servi par un serveur dédié sur le port interne 9100, jamais par l'API publique (ADR-0014)
SEPARATE_PORT_PATHS = {"/metrics"}
CONTRACT = yaml.safe_load((Path(__file__).parents[1] / "openapi.yml").read_text(encoding="utf-8"))
EXPECTED = [
    (path, method, operation)
    for path, item in CONTRACT["paths"].items()
    for method, operation in item.items()
    if operation.get("x-session", 99) <= SESSION and path not in SEPARATE_PORT_PATHS
]


@pytest.mark.parametrize("path,method,operation", EXPECTED, ids=[f"{m.upper()} {p}" for p, m, _ in EXPECTED])
def test_operation_matches_contract(client, path, method, operation):
    generated = client.app.openapi()["paths"].get(path, {}).get(method)
    assert generated is not None, f"{method.upper()} {path} absent du code"
    assert generated["operationId"] == operation["operationId"]
    assert set(generated["responses"]) == set(operation["responses"])


def test_order_features_required_fields_match(client):
    expected = set(CONTRACT["components"]["schemas"]["OrderFeatures"]["required"])
    generated = client.app.openapi()["components"]["schemas"]["OrderFeatures"]
    assert set(generated["required"]) == expected
    assert generated["additionalProperties"] is False


def test_every_contract_operation_is_checked():
    """Aucune opération du contrat ne doit échapper au test (sauf /metrics, servi à part)."""
    delivered = {(path, method) for path, method, _ in EXPECTED}
    declared = {
        (path, method) for path, item in CONTRACT["paths"].items() for method in item
        if path not in SEPARATE_PORT_PATHS
    }
    assert delivered == declared
