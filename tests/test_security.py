import socket
import sqlite3

import pytest
from fastapi.testclient import TestClient
from pytest_socket import SocketConnectBlockedError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from selection_agent.admin import create_user
from selection_agent.app import create_app
from selection_agent.config import Settings
from selection_agent.db import Database, migrate

ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "TEST_ONLY_NotARealPassword_123"


@pytest.fixture
def client(tmp_path):
    settings = Settings(data_dir=tmp_path, public_origin=ORIGIN)
    migrate(settings)
    create_user(Database(settings), "member", PASSWORD, "selector", ["test"])
    return TestClient(create_app(settings), base_url=ORIGIN, raise_server_exceptions=False)


def test_csrf_origin_and_forged_identity_cannot_change_a_session(client):
    body = {"username": "member", "password": PASSWORD}
    assert client.post("/api/session/login", json=body).status_code == 403
    assert client.post("/api/session/login", json=body, headers={"Origin": "https://untrusted.invalid"}).status_code == 403
    assert client.post("/api/session/login", json={**body, "is_test_owner": True}, headers={"Origin": ORIGIN}).status_code == 422
    identity = client.post("/api/session/login", json=body, headers={"Origin": ORIGIN}).json()
    assert client.post("/api/session/logout", headers={"Origin": ORIGIN}).status_code == 403
    assert client.post("/api/session/logout", headers={"Origin": ORIGIN, "X-CSRF-Token": "forged"}).status_code == 403
    assert client.get("/api/session").json()["username"] == "member"
    assert identity["effective_test_owner"] is False
    assert client.post("/api/users", json=body, headers={"Origin": ORIGIN}).status_code == 404


def test_errors_never_echo_passwords_and_private_responses_are_not_cached(client):
    for body in ({"username": "member", "password": "FAKE_WRONG_PASSWORD"},
                 {"username": "unknown", "password": "FAKE_WRONG_PASSWORD"},
                 {"username": "member", "password": "FAKE_WRONG_PASSWORD", "role": "supervisor"}):
        response = client.post("/api/session/login", json=body, headers={"Origin": ORIGIN})
        assert response.status_code in {401, 422}
        assert "FAKE_WRONG_PASSWORD" not in response.text
        assert "no-store" in response.headers["cache-control"]
        assert set(response.json()) == {"code"}


def test_https_cookie_has_secure_flag(tmp_path):
    settings = Settings(data_dir=tmp_path, public_origin="https://local.example.invalid")
    migrate(settings)
    create_user(Database(settings), "member", PASSWORD, "selector", ["test"])
    client = TestClient(create_app(settings), base_url=settings.public_origin)
    response = client.post("/api/session/login", json={"username": "member", "password": PASSWORD},
                           headers={"Origin": settings.public_origin})
    assert response.status_code == 200
    assert "Secure" in response.headers["set-cookie"]


def test_foreign_keys_protect_grants_on_new_connections(tmp_path):
    """Verify the public storage constraint, not an HTTP implementation side effect."""
    settings = Settings(data_dir=tmp_path)
    migrate(settings)
    database = Database(settings)
    user_id = create_user(database, "member", PASSWORD, "selector", ["test"])
    for _ in range(2):
        database.engine.dispose()
        with database.engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert connection.exec_driver_sql("PRAGMA journal_mode").scalar_one() == "delete"
            with pytest.raises(IntegrityError):
                connection.execute(text("INSERT INTO sessions VALUES (:token, :user, 'formal', 2000)"),
                                   {"token": "test-only-invalid-session", "user": user_id})
            connection.rollback()


def test_external_network_is_blocked():
    with pytest.raises(SocketConnectBlockedError):
        socket.create_connection(("203.0.113.1", 443), timeout=0.1)


def test_storage_lock_returns_a_safe_error_without_revoking_the_session(client, tmp_path):
    identity = client.post("/api/session/login", json={"username": "member", "password": PASSWORD},
                           headers={"Origin": ORIGIN}).json()
    headers = {"Origin": ORIGIN, "X-CSRF-Token": identity["csrf_token"]}
    with sqlite3.connect(tmp_path / "selection.sqlite3") as lock:
        lock.execute("BEGIN IMMEDIATE")
        blocked = client.post("/api/session/logout", headers=headers)
        assert blocked.status_code == 503
        assert blocked.json() == {"code": "storage_busy"}
        lock.rollback()
    assert client.get("/api/session").status_code == 200
    assert client.post("/api/session/logout", headers=headers).status_code == 204
