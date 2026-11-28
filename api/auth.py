"""Login with JWT (JSON Web Token).

Flow: POST /auth/login with username + password → server returns a signed token →
the dashboard sends it with every request ("Authorization: Bearer <token>").
Images and the live stream can't send headers from an <img> tag, so they accept ?token=.
"""
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordBearer

from app.settings import env

SECRET = env("JWT_SECRET", "change-me-in-env")
ALGO = "HS256"
TOKEN_HOURS = 12
ADMIN_USER = env("ADMIN_USERNAME", "admin")
ADMIN_PASS = env("ADMIN_PASSWORD", "admin")

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


def check_credentials(username: str, password: str) -> bool:
    return username == ADMIN_USER and password == ADMIN_PASS


def create_token(username: str) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS)
    return jwt.encode({"sub": username, "exp": exp}, SECRET, algorithm=ALGO)


def _verify(token: str | None) -> str:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not logged in")
    try:
        return jwt.decode(token, SECRET, algorithms=[ALGO])["sub"]
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token")


def require_user(header_token: str | None = Depends(oauth2), token: str | None = Query(None)) -> str:
    """Use as a dependency: accepts the Authorization header OR ?token= in the URL."""
    return _verify(header_token or token)
