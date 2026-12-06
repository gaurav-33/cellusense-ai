"""FastAPI dependencies: settings, DB session, current user."""
from __future__ import annotations

from typing import Iterator, Optional

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import User
from app.security import decode_token
from .errors import ApiError

bearer = HTTPBearer(auto_error=False)


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> Iterator[Session]:
    db = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


def _user_from_credentials(creds: Optional[HTTPAuthorizationCredentials], settings: Settings, db: Session) -> Optional[User]:
    if creds is None:
        return None
    try:
        payload = decode_token(creds.credentials, settings.secret_key)
    except jwt.PyJWTError:
        raise ApiError(401, "invalid_token", "invalid or expired token")
    user = db.get(User, int(payload["sub"]))
    if user is None:
        raise ApiError(401, "invalid_token", "user no longer exists")
    return user


def optional_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
                  settings: Settings = Depends(get_settings), db: Session = Depends(get_db)) -> Optional[User]:
    return _user_from_credentials(creds, settings, db)


def current_user(user: Optional[User] = Depends(optional_user)) -> User:
    if user is None:
        raise ApiError(401, "unauthorized", "authentication required: log in and send 'Authorization: Bearer <token>'")
    if user.role == "viewer":
        raise ApiError(403, "forbidden", "viewer accounts are read-only")
    return user
