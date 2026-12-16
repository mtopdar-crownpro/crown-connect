import uuid
from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.security import decode_token
from app.models.identity import AuditLog, PlatformRole, User

DB = Annotated[Session, Depends(get_db)]
_bearer = HTTPBearer(auto_error=False)


def _user_from(db: Session, creds: HTTPAuthorizationCredentials | None) -> User | None:
    if creds is None:
        return None
    try:
        uid = decode_token(creds.credentials)
    except jwt.PyJWTError as exc:
        raise ApiError(401, "UNAUTHENTICATED", "Invalid or expired token") from exc
    user = db.get(User, uid)
    if not user or not user.is_active:
        raise ApiError(401, "UNAUTHENTICATED", "Account not active")
    return user


def optional_user(
    db: DB, creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> User | None:
    return _user_from(db, creds)


def current_user(
    db: DB, creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> User:
    user = _user_from(db, creds)
    if user is None:
        raise ApiError(401, "UNAUTHENTICATED", "Sign in required")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
OptionalUser = Annotated[User | None, Depends(optional_user)]


def require_roles(*roles: PlatformRole):
    """Backend permission check. UI hiding alone is not authorisation (spec 2.1)."""

    def dep(user: CurrentUser) -> User:
        if user.platform_role not in roles and user.platform_role != PlatformRole.admin:
            raise ApiError(403, "FORBIDDEN", "You do not have permission for this action")
        return user

    return dep


def audit(
    db: Session, request: Request, actor: User | None, action: str, entity: str,
    entity_id: uuid.UUID | str | None = None, detail: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_id=actor.id if actor else None,
            action=action,
            entity=entity,
            entity_id=str(entity_id) if entity_id else None,
            detail=detail or {},
            correlation_id=getattr(request.state, "correlation_id", None),
        )
    )
