from fastapi.testclient import TestClient

from selection_agent.admin import create_user
from selection_agent.app import create_app
from selection_agent.config import Settings
from selection_agent.db import Database, migrate


ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "TEST_ONLY_NotARealPassword_123"


def test_login_survives_app_restart_and_logout_revokes_cookie(tmp_path):
    settings = Settings(data_dir=tmp_path, public_origin=ORIGIN)
    migrate(settings)
    database = Database(settings)
    create_user(database, "selector", PASSWORD, "selector", ["formal", "test"])
    client = TestClient(create_app(settings), base_url=ORIGIN)
    assert client.get("/api/session").status_code == 401
    login = client.post(
        "/api/session/login",
        json={"username": "selector", "password": PASSWORD},
        headers={"Origin": ORIGIN},
    )
    assert login.status_code == 200
    assert login.json()["username"] == "selector"
    assert login.json()["scope"] == "formal"
    assert "HttpOnly" in login.headers["set-cookie"]
    assert "SameSite=lax" in login.headers["set-cookie"]
    assert PASSWORD not in login.text
    restarted = TestClient(create_app(settings), base_url=ORIGIN)
    restarted.cookies.update(client.cookies)
    assert restarted.get("/api/session").json()["username"] == "selector"
    logout = restarted.post(
        "/api/session/logout",
        headers={"Origin": ORIGIN, "X-CSRF-Token": login.json()["csrf_token"]},
    )
    assert logout.status_code == 204
    assert client.get("/api/session").status_code == 401


def test_scope_and_test_owner_are_checked_on_the_server(tmp_path):
    settings = Settings(data_dir=tmp_path, public_origin=ORIGIN)
    migrate(settings)
    database = Database(settings)
    create_user(database, "owner", PASSWORD, "selector", ["formal", "test"], is_test_owner=True)
    create_user(database, "ordinary", PASSWORD, "selector", ["test"])
    client = TestClient(create_app(settings), base_url=ORIGIN)
    owner = client.post("/api/session/login", json={"username": "owner", "password": PASSWORD},
                        headers={"Origin": ORIGIN}).json()
    headers = {"Origin": ORIGIN, "X-CSRF-Token": owner["csrf_token"]}
    assert owner["effective_test_owner"] is False
    assert "decide" not in owner["permissions"]
    switched = client.post("/api/session/scope", json={"scope": "test"}, headers=headers)
    assert switched.status_code == 200
    assert switched.json()["effective_test_owner"] is True
    assert "decide" in switched.json()["permissions"]
    assert client.get("/api/workspaces/formal").status_code == 409
    assert client.get("/api/workspaces/test").json()["scope"] == "test"
    returned = client.post("/api/session/scope", json={"scope": "formal"}, headers=headers)
    assert returned.json()["effective_test_owner"] is False
    assert "decide" not in returned.json()["permissions"]
    ordinary = client.post("/api/session/login", json={"username": "ordinary", "password": PASSWORD},
                           headers={"Origin": ORIGIN}).json()
    headers["X-CSRF-Token"] = ordinary["csrf_token"]
    assert ordinary["effective_test_owner"] is False
    assert "decide" not in ordinary["permissions"]
    assert client.post("/api/session/scope", json={"scope": "formal"}, headers=headers).status_code == 403
    assert client.post("/api/session/scope", json={"scope": "test", "is_test_owner": True}, headers=headers).status_code == 422
    assert client.get("/api/workspaces/formal?is_test_owner=true").status_code == 403
