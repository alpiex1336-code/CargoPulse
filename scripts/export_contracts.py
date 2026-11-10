"""Export canonical OpenAPI and JSON Schemas without a running database."""

import json
from pathlib import Path

from cargopulse_contracts import ScenarioSnapshot, SolutionPlan

from packages.contracts.routes import contract_app

root = Path(__file__).resolve().parents[1]
target = root / "packages/contracts"
(target / "openapi.json").write_text(json.dumps(contract_app().openapi(), indent=2) + "\n")
for model in (ScenarioSnapshot, SolutionPlan):
    (target / f"{model.__name__}.schema.json").write_text(
        json.dumps(model.model_json_schema(mode="serialization"), indent=2) + "\n"
    )
