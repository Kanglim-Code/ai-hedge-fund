"""Single-user authentication with signed, server-side-verifiable sessions."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from collections import defaultdict, deque
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

COOKIE_NAME = "finance_session"
PUBLIC_PATHS = {"/", "/auth/login", "/favicon.ico"}
PUBLIC_PREFIXES = ("/assets/", "/agent/update/")
SESSION_TTL_SECONDS = 12 * 60 * 60
LOGIN_WINDOW_SECONDS = 5 * 60
LOGIN_MAX_FAILURES = 5
_login_failures: dict[str, deque[float]] = defaultdict(deque)


class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=12, max_length=256)


class AuthStore:
    def __init__(self) -> None:
        self.username = os.getenv("APP_AUTH_USERNAME", "klchoi").strip()
        self.path = Path(os.getenv("APP_AUTH_FILE", "app/backend/auth.json"))
        self.session_secret = os.getenv("APP_SESSION_SECRET", "").encode()
        if len(self.session_secret) < 32:
            raise RuntimeError("APP_SESSION_SECRET must contain at least 32 characters")
        self._initialize()

    def _initialize(self) -> None:
        if self.path.exists():
            return
        initial_password = os.getenv("APP_INITIAL_PASSWORD", "")
        if not initial_password:
            raise RuntimeError("APP_INITIAL_PASSWORD is required for first-time authentication setup")
        self._write({
            "username": self.username,
            "password_hash": hash_password(initial_password),
            "session_version": 1,
        })

    def read(self) -> dict[str, object]:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def verify(self, username: str, password: str) -> bool:
        record = self.read()
        return hmac.compare_digest(str(record["username"]), username) and verify_password(
            password, str(record["password_hash"])
        )

    def change_password(self, current_password: str, new_password: str) -> None:
        record = self.read()
        if not verify_password(current_password, str(record["password_hash"])):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        if hmac.compare_digest(current_password, new_password):
            raise HTTPException(status_code=400, detail="New password must be different")
        record["password_hash"] = hash_password(new_password)
        record["session_version"] = int(record["session_version"]) + 1
        self._write(record)

    def issue_session(self) -> str:
        record = self.read()
        payload = {
            "u": record["username"],
            "v": record["session_version"],
            "exp": int(time.time()) + SESSION_TTL_SECONDS,
            "n": secrets.token_hex(8),
        }
        encoded = _b64(json.dumps(payload, separators=(",", ":")).encode())
        signature = _b64(hmac.new(self.session_secret, encoded.encode(), hashlib.sha256).digest())
        return f"{encoded}.{signature}"

    def validate_session(self, token: str | None) -> bool:
        if not token:
            return False
        try:
            encoded, signature = token.split(".", 1)
            expected = _b64(hmac.new(self.session_secret, encoded.encode(), hashlib.sha256).digest())
            if not hmac.compare_digest(signature, expected):
                return False
            payload = json.loads(_b64decode(encoded))
            record = self.read()
            return (
                payload["u"] == record["username"]
                and int(payload["v"]) == int(record["session_version"])
                and int(payload["exp"]) >= int(time.time())
            )
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return False

    def _write(self, record: dict[str, object]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent, delete=False) as handle:
            json.dump(record, handle, indent=2)
            temp_path = Path(handle.name)
        try:
            os.chmod(temp_path, 0o600)
            temp_path.replace(self.path)
        finally:
            temp_path.unlink(missing_ok=True)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${_b64(salt)}${_b64(derived)}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, n, r, p, salt, expected = encoded.split("$")
        if algorithm != "scrypt":
            return False
        actual = hashlib.scrypt(
            password.encode(), salt=_b64decode(salt), n=int(n), r=int(r), p=int(p), dklen=32
        )
        return hmac.compare_digest(actual, _b64decode(expected))
    except (ValueError, TypeError):
        return False


def _b64(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def get_store() -> AuthStore:
    return AuthStore()


def _cookie_path() -> str:
    value = os.getenv("APP_COOKIE_PATH", "/").strip()
    return value if value.startswith("/") else "/"


def _check_login_limit(client: str) -> None:
    now = time.time()
    if client not in _login_failures and len(_login_failures) >= 1000:
        _login_failures.pop(next(iter(_login_failures)))
    failures = _login_failures[client]
    while failures and now - failures[0] > LOGIN_WINDOW_SECONDS:
        failures.popleft()
    if len(failures) >= LOGIN_MAX_FAILURES:
        raise HTTPException(status_code=429, detail="Too many login attempts")


class AuthenticationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path.rstrip("/") or "/"
        if path in PUBLIC_PATHS or any(path.startswith(prefix) for prefix in PUBLIC_PREFIXES):
            return await call_next(request)
        if not get_store().validate_session(request.cookies.get(COOKIE_NAME)):
            return Response(
                content='{"detail":"Authentication required"}',
                status_code=status.HTTP_401_UNAUTHORIZED,
                media_type="application/json",
            )
        return await call_next(request)


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", status_code=status.HTTP_204_NO_CONTENT)
def login(payload: LoginRequest, request: Request) -> Response:
    remote = request.client.host if request.client else "unknown"
    client = f"{remote}:{payload.username.strip().lower()}"
    _check_login_limit(client)
    store = get_store()
    if not store.verify(payload.username, payload.password):
        _login_failures[client].append(time.time())
        raise HTTPException(status_code=401, detail="Invalid username or password")
    _login_failures.pop(client, None)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.set_cookie(
        COOKIE_NAME,
        store.issue_session(),
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=os.getenv("APP_COOKIE_SECURE", "true").lower() not in {"0", "false", "no"},
        samesite="strict",
        path=_cookie_path(),
    )
    return response


@router.get("/session")
def session(request: Request) -> dict[str, str]:
    store = get_store()
    if not store.validate_session(request.cookies.get(COOKIE_NAME)):
        raise HTTPException(status_code=401, detail="Authentication required")
    return {"username": store.username}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout() -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(COOKIE_NAME, path=_cookie_path())
    return response


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(payload: ChangePasswordRequest, request: Request) -> Response:
    store = get_store()
    if not store.validate_session(request.cookies.get(COOKIE_NAME)):
        raise HTTPException(status_code=401, detail="Authentication required")
    store.change_password(payload.current_password, payload.new_password)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(COOKIE_NAME, path=_cookie_path())
    return response
