from typing import Annotated
import jwt
from fastapi import (
    Depends,
    HTTPException,
    Request,
    status,
)
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials,
)
from pydantic import ValidationError
from sqlalchemy.orm import Session
from commerce.database import get_db
from commerce.enums import UserRole
from commerce.models.user import User
from commerce.security import decode_access_token

bearer_scheme = HTTPBearer(
    scheme_name="JWT Authentication",
    bearerFormat="JWT",
    description="Enter the JWT access token obtained from the login endpoint.",
    auto_error=False,
)

DatabaseSession = Annotated[
    Session,
    Depends(get_db),
]

AccessToken = Annotated[
    HTTPAuthorizationCredentials | None,
    Depends(bearer_scheme),
]

def credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication credentials.",
        headers={
            "WWW-Authenticate": "Bearer",
        },
    )

def get_current_user(
    db: DatabaseSession,
    token: AccessToken,
) -> User:
    if token is None:
        raise credentials_exception()
    if token.scheme.lower() != "bearer":
        raise credentials_exception()
    try:
        token_payload = decode_access_token(
            token.credentials
        )
    except (
        jwt.InvalidTokenError,
        ValidationError,
    ):
        raise credentials_exception()
    user = db.get(
        User,
        token_payload.sub,
    )
    if user is None:
        raise credentials_exception()
    if not user.is_active:
        raise credentials_exception()
    if user.token_version != token_payload.ver:
        raise credentials_exception()
    return user

def require_roles(*allowed_roles: UserRole):
    def role_checker(
        current_user: CurrentUser,
    ) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions.",
            )
        return current_user
    return role_checker

require_admin = require_roles(
    UserRole.ADMIN,
)

require_support = require_roles(
    UserRole.ADMIN,
    UserRole.SUPPORT_AGENT,
)

require_internal_user = require_roles(
    UserRole.ADMIN,
    UserRole.SUPPORT_AGENT,
    UserRole.AI_AGENT,
)

def require_admin_write_access(
    request: Request,
    current_user: CurrentUser,
) -> User:
    if request.method in {
        "GET",
        "HEAD",
        "OPTIONS",
    }:
        return current_user
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator permission is required.",
        )
    return current_user

def require_support_write_access(
    request: Request,
    current_user: CurrentUser,
) -> User:
    if request.method in {
        "GET",
        "HEAD",
        "OPTIONS",
    }:
        return current_user
    if current_user.role not in {
        UserRole.ADMIN,
        UserRole.SUPPORT_AGENT,
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Support or administrator permission is required.",
        )
    return current_user

CurrentUser = Annotated[
    User,
    Depends(get_current_user),
]

AdminUser = Annotated[
    User,
    Depends(require_admin),
]

SupportUser = Annotated[
    User,
    Depends(require_support),
]