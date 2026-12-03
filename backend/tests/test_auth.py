import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services import auth  # noqa: E402


@pytest.fixture()
def auth_client(tmp_path, monkeypatch):
    """Provides an isolated TestClient wired to a temporary SQLite users DB."""
    db_file = tmp_path / "test_users.db"
    secret_file = tmp_path / ".auth_secret"
    monkeypatch.setattr(auth, "DB_PATH", db_file)
    monkeypatch.setattr(auth, "SECRET_FILE", secret_file)
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("VITE_GOOGLE_CLIENT_ID", raising=False)
    auth._init_db()

    app = FastAPI()
    app.include_router(auth.router)
    return TestClient(app)


def test_register_login_and_me_flow(auth_client):
    reg_res = auth_client.post(
        "/api/auth/register",
        json={"name": "Aarav", "email": "aarav@example.com", "password": "secret123"},
    )
    assert reg_res.status_code == 200
    reg_data = reg_res.json()
    assert reg_data["user"]["email"] == "aarav@example.com"
    assert reg_data["user"]["provider"] == "email"
    assert reg_data["access_token"]

    # Duplicate email rejected
    dup_res = auth_client.post(
        "/api/auth/register",
        json={"name": "Aarav 2", "email": "aarav@example.com", "password": "secret123"},
    )
    assert dup_res.status_code == 409

    # Wrong password rejected
    bad_login = auth_client.post(
        "/api/auth/login",
        json={"email": "aarav@example.com", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # Correct login succeeds and /me verifies token
    login_res = auth_client.post(
        "/api/auth/login",
        json={"email": "aarav@example.com", "password": "secret123"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    me_res = auth_client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["user"]["name"] == "Aarav"


def test_google_login_verification_and_upsert(auth_client, monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client-id.apps.googleusercontent.com")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "iss": "https://accounts.google.com",
        "aud": "test-client-id.apps.googleusercontent.com",
        "sub": "google-sub-999",
        "email": "singer@gmail.com",
        "email_verified": "true",
        "name": "Karaoke Singer",
        "picture": "https://example.com/avatar.jpg",
        "exp": "9999999999",
    }

    with patch("services.auth.requests.get", return_value=mock_resp) as mock_get:
        res = auth_client.post("/api/auth/google", json={"credential": "header.payload.signature"})
        assert res.status_code == 200
        mock_get.assert_called_once()

    data = res.json()
    assert data["user"]["email"] == "singer@gmail.com"
    assert data["user"]["provider"] == "google"
    assert data["user"]["picture"] == "https://example.com/avatar.jpg"

    # Config endpoint exposes configured client ID
    cfg_res = auth_client.get("/api/auth/config")
    assert cfg_res.status_code == 200
    assert cfg_res.json()["google_enabled"] is True
    assert cfg_res.json()["google_client_id"] == "test-client-id.apps.googleusercontent.com"
