import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, Optional

import requests
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "users.db"
SECRET_FILE = DATA_DIR / ".auth_secret"
TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


def _load_env_file_vars() -> None:
    """Loads key=value pairs from root .env or backend/.env without overriding existing env vars."""
    for env_path in (ROOT_DIR / ".env", BACKEND_DIR / ".env"):
        if not env_path.is_file():
            continue
        try:
            for raw_line in env_path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
        except OSError:
            pass


_load_env_file_vars()


def get_google_client_id() -> str:
    """Returns configured Google OAuth Client ID from environment variables."""
    _load_env_file_vars()
    return (
        os.environ.get("GOOGLE_CLIENT_ID")
        or os.environ.get("VITE_GOOGLE_CLIENT_ID")
        or ""
    ).strip()


def _get_auth_secret() -> bytes:
    """Returns a stable HMAC signing secret for session tokens."""
    env_secret = os.environ.get("AUTH_SECRET_KEY", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    if SECRET_FILE.is_file():
        try:
            stored = SECRET_FILE.read_text(encoding="utf-8").strip()
            if stored:
                return stored.encode("utf-8")
        except OSError:
            pass
    generated = secrets.token_urlsafe(48)
    try:
        SECRET_FILE.write_text(generated, encoding="utf-8")
    except OSError:
        pass
    return generated.encode("utf-8")


def _init_db() -> None:
    """Initializes the SQLite users table if it does not exist."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                picture TEXT,
                provider TEXT NOT NULL DEFAULT 'email',
                google_sub TEXT UNIQUE,
                password_hash TEXT,
                created_at REAL NOT NULL,
                last_login_at REAL NOT NULL
            )
            """
        )
        conn.commit()


_init_db()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def create_access_token(user: Dict[str, Any], ttl_seconds: int = TOKEN_TTL_SECONDS) -> str:
    """Creates a compact HMAC-SHA256 signed token containing user identity and expiry."""
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user["id"],
        "email": user["email"],
        "name": user["name"],
        "provider": user["provider"],
        "iat": now,
        "exp": now + ttl_seconds,
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(_get_auth_secret(), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"


def decode_access_token(token: str) -> Dict[str, Any]:
    """Verifies signature and expiration of an access token, returning its payload."""
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=401, detail="Invalid session token format.")

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(_get_auth_secret(), signing_input, hashlib.sha256).digest()

    try:
        actual_sig = _b64url_decode(sig_b64)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Malformed session signature.") from exc

    if not hmac.compare_digest(expected_sig, actual_sig):
        raise HTTPException(status_code=401, detail="Invalid session signature.")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid session payload.") from exc

    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")

    return payload


def _hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt_bytes = salt or secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, 120_000)
    return f"{salt_bytes.hex()}${derived.hex()}"


def _verify_password(password: str, stored_hash: Optional[str]) -> bool:
    if not stored_hash or "$" not in stored_hash:
        return False
    salt_hex, hash_hex = stored_hash.split("$", 1)
    try:
        salt_bytes = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    candidate = _hash_password(password, salt=salt_bytes)
    return hmac.compare_digest(candidate, f"{salt_hex}${hash_hex}")


def _row_to_user(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "picture": row["picture"],
        "provider": row["provider"],
    }


def _get_user_by_id(user_id: str) -> Optional[Dict[str, Any]]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _row_to_user(row) if row else None


def verify_google_id_token(credential: str) -> Dict[str, Any]:
    """
    Verifies a Google Identity Services ID token against Google's tokeninfo endpoint.
    Checks issuer, verified email status, expiration, and audience (when GOOGLE_CLIENT_ID is set).
    """
    if not credential or not credential.strip():
        raise HTTPException(status_code=400, detail="Missing Google ID token credential.")

    try:
        resp = requests.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": credential.strip()},
            timeout=10,
        )
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=503,
            detail="Unable to reach Google authentication servers to verify credential.",
        ) from exc

    if resp.status_code != 200:
        raise HTTPException(status_code=401, detail="Invalid or expired Google sign-in token.")

    info = resp.json()
    issuer = info.get("iss", "")
    if issuer not in {"accounts.google.com", "https://accounts.google.com"}:
        raise HTTPException(status_code=401, detail="Invalid Google token issuer.")

    expected_client_id = get_google_client_id()
    if expected_client_id and info.get("aud") != expected_client_id:
        raise HTTPException(
            status_code=401,
            detail="Google token audience does not match configured GOOGLE_CLIENT_ID.",
        )

    email = (info.get("email") or "").strip().lower()
    email_verified = str(info.get("email_verified", "")).lower() == "true"
    sub = (info.get("sub") or "").strip()
    if not email or not sub or not email_verified:
        raise HTTPException(
            status_code=401,
            detail="Google account must have a verified email address.",
        )

    try:
        exp = int(info.get("exp", 0))
    except (TypeError, ValueError):
        exp = 0
    if exp <= int(time.time()):
        raise HTTPException(status_code=401, detail="Google token has expired.")

    name = (info.get("name") or email.split("@")[0]).strip()
    picture = (info.get("picture") or "").strip() or None
    return {
        "sub": sub,
        "email": email,
        "name": name,
        "picture": picture,
    }


def upsert_google_user(google_profile: Dict[str, Any]) -> Dict[str, Any]:
    """Creates or updates a user record from a verified Google profile."""
    now = time.time()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        existing = conn.execute(
            "SELECT * FROM users WHERE google_sub = ? OR email = ?",
            (google_profile["sub"], google_profile["email"]),
        ).fetchone()

        if existing:
            conn.execute(
                """
                UPDATE users
                SET name = ?, picture = COALESCE(?, picture), google_sub = ?, provider = 'google', last_login_at = ?
                WHERE id = ?
                """,
                (
                    google_profile["name"],
                    google_profile["picture"],
                    google_profile["sub"],
                    now,
                    existing["id"],
                ),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM users WHERE id = ?", (existing["id"],)).fetchone()
            return _row_to_user(updated)

        user_id = f"usr_{secrets.token_hex(12)}"
        conn.execute(
            """
            INSERT INTO users (id, email, name, picture, provider, google_sub, password_hash, created_at, last_login_at)
            VALUES (?, ?, ?, ?, 'google', ?, NULL, ?, ?)
            """,
            (
                user_id,
                google_profile["email"],
                google_profile["name"],
                google_profile["picture"],
                google_profile["sub"],
                now,
                now,
            ),
        )
        conn.commit()
        created = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _row_to_user(created)


def get_current_user(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    """FastAPI dependency extracting and validating the current Bearer session user."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authentication required.")
    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token)
    user = _get_user_by_id(payload["sub"])
    if not user:
        raise HTTPException(status_code=401, detail="User account no longer exists.")
    return user


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class GoogleAuthRequest(BaseModel):
    credential: str = Field(..., min_length=10)


router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.get("/config")
def get_auth_config():
    """Returns public authentication configuration such as the Google Client ID."""
    client_id = get_google_client_id()
    return {
        "google_client_id": client_id,
        "google_enabled": bool(client_id),
    }


@router.post("/register")
def register_user(body: RegisterRequest):
    """Registers a new email/password account and returns a session token."""
    email = body.email.strip().lower()
    name = body.name.strip()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if not name:
        raise HTTPException(status_code=400, detail="Display name is required.")

    now = time.time()
    password_hash = _hash_password(body.password)

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            raise HTTPException(
                status_code=409,
                detail="An account with this email already exists. Please sign in instead.",
            )

        user_id = f"usr_{secrets.token_hex(12)}"
        conn.execute(
            """
            INSERT INTO users (id, email, name, picture, provider, google_sub, password_hash, created_at, last_login_at)
            VALUES (?, ?, ?, NULL, 'email', NULL, ?, ?, ?)
            """,
            (user_id, email, name, password_hash, now, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    user = _row_to_user(row)
    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "user": user,
    }


@router.post("/login")
def login_user(body: LoginRequest):
    """Authenticates an email/password account and returns a session token."""
    email = body.email.strip().lower()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not row:
            raise HTTPException(status_code=401, detail="Invalid email or password.")

        if row["provider"] == "google" and not row["password_hash"]:
            raise HTTPException(
                status_code=400,
                detail="This email uses Google Sign-In. Please click 'Continue with Google'.",
            )

        if not _verify_password(body.password, row["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email or password.")

        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (time.time(), row["id"]))
        conn.commit()

    user = _row_to_user(row)
    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "user": user,
    }


@router.post("/google")
def login_with_google(body: GoogleAuthRequest):
    """Verifies a Google Identity Services ID token and signs in or registers the user."""
    profile = verify_google_id_token(body.credential)
    user = upsert_google_user(profile)
    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "user": user,
    }


@router.get("/me")
def get_me(current_user: Dict[str, Any] = Depends(get_current_user)):
    """Returns the authenticated user's profile."""
    return {"user": current_user}
