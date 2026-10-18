import pytest
from fastapi.testclient import TestClient

from selection_agent.admin import configure_user, create_user
from selection_agent.app import create_app
from selection_agent.config import Settings
from selection_agent.db import Database, migrate

ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "TEST_ONLY_NotARealPassword_123"


def test_expiration_disable_and_role_changes_revoke_access(tmp_path):
    settings = Settings(data_dir=tmp_path, public_origin=ORIGIN, session_seconds=60)
    migrate(settings)
    database = Database(settings)
    create_user(database, "member", PASSWORD, "selector", ["formal"])
    now = [1000]
    client = TestClient(create_app(settings, clock=lambda: now[0]), base_url=ORIGIN)

    def login():
        return client.post("/api/session/login", json={"username": "member", "password": PASSWORD},
                           headers={"Origin": ORIGIN})

    assert login().status_code == 200
    now[0] += 60
    assert client.get("/api/session").status_code == 401
    assert login().status_code == 200
    configure_user(database, "member", "supervisor", ["formal"], False, False)
    assert client.get("/api/session").status_code == 401
    supervisor = login()
    assert "decide" in supervisor.json()["permissions"]
    assert "import" not in supervisor.json()["permissions"]
    configure_user(database, "member", "supervisor", ["formal"], False, True)
    assert client.get("/api/session").status_code == 401
    assert login().status_code == 401


def test_migration_is_repeatable_and_account_capacity_is_bounded(tmp_path):
    settings = Settings(data_dir=tmp_path, public_origin=ORIGIN)
    migrate(settings)
    database = Database(settings)
    for i in range(5):
        create_user(database, f"user{i}", PASSWORD, "selector", ["test"])
    migrate(settings)
    with pytest.raises(ValueError, match="five"):
        create_user(database, "sixth", PASSWORD, "selector", ["test"])
    client = TestClient(create_app(settings), base_url=ORIGIN)
    assert client.post("/api/session/login", json={"username": "user0", "password": PASSWORD},
                       headers={"Origin": ORIGIN}).status_code == 200
