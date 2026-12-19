import hashlib
import hmac
import secrets
import time

import jwt
from fastapi import Header, HTTPException

from . import config


def new_device_key() -> str:
    return "ag_" + secrets.token_urlsafe(24)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def admin_enabled() -> bool:
    return bool(config.ADMIN_PASSWORD)


def check_admin_password(password: str) -> bool:
    return admin_enabled() and hmac.compare_digest(password.encode(), config.ADMIN_PASSWORD.encode())


def make_admin_token() -> str:
    return jwt.encode({"sub": "admin", "exp": int(time.time()) + 12 * 3600}, config.SECRET_KEY, algorithm="HS256")


def require_admin(authorization: str = Header(default="")) -> None:
    if not admin_enabled():
        raise HTTPException(503, "Admin is switched off. Set the ADMIN_PASSWORD environment variable to turn it on.")
    token = authorization[7:] if authorization.lower().startswith("bearer ") else ""
    try:
        jwt.decode(token, config.SECRET_KEY, algorithms=["HS256"])
    except Exception:  # noqa: BLE001
        raise HTTPException(401, "Sign in as admin first.")
