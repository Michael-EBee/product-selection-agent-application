from fastapi.testclient import TestClient

from selection_agent.app import create_app
from selection_agent.config import Settings


def test_api_contract_includes_storage_failure_responses(tmp_path):
    client = TestClient(create_app(Settings(data_dir=tmp_path)))
    schema = client.get("/openapi.json").json()
    for path, operations in schema["paths"].items():
        if path.startswith("/api/"):
            for operation in operations.values():
                error = operation["responses"]["503"]["content"]["application/json"]["schema"]
                assert error == {"$ref": "#/components/schemas/ErrorView"}
