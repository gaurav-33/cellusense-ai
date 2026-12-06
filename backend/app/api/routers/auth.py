from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import current_user, get_db, get_settings
from app.api.errors import ApiError
from app.api.schemas import LoginRequest, RegisterRequest
from app.config import Settings
from app.db.models import User
from app.security import create_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _token_response(user: User, settings: Settings) -> dict:
    token = create_token(user.id, user.email, user.role, settings.secret_key, settings.token_minutes)
    return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "email": user.email, "role": user.role}}


@router.post("/register", status_code=201)
def register(body: RegisterRequest, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    if not settings.allow_registration:
        raise ApiError(403, "registration_disabled", "self-registration is disabled on this server")
    email = body.email.lower()
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise ApiError(409, "email_taken", "an account with this email already exists")
    first = db.scalar(select(func.count()).select_from(User)) == 0
    user = User(email=email, password_hash=hash_password(body.password), role="admin" if first else "analyst")
    db.add(user)
    db.commit()
    return _token_response(user, settings)


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise ApiError(401, "bad_credentials", "incorrect email or password")
    return _token_response(user, settings)


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "role": user.role}
