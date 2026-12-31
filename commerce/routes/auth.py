from typing import Annotated
from uuid import UUID
from fastapi import (
    APIRouter,
    Depends,
    Query,
    status,
)
from commerce.dependencies.auth import (
    AdminUser,
    CurrentUser,
    DatabaseSession,
)
from commerce.enums import UserRole
from commerce.schemas.auth import (
    LoginRequest,
    MessageResponse,
    PasswordChange,
    TokenResponse,
    UserCreate,
    UserListResponse,
    UserResponse,
    UserRoleUpdate,
    UserStatusUpdate,
)
from commerce.services.auth import (
    authenticate_user,
    change_password,
    create_user,
    get_user,
    list_users,
    logout_user,
    update_user_role,
    update_user_status,
)
from common.routing import LoggingRoute

router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Authentication"],
    route_class=LoggingRoute,
)

@router.post(
    "/login",
    response_model=TokenResponse,
)
def login_endpoint(
    payload: LoginRequest,
    db: DatabaseSession,
):
    return authenticate_user(
        db=db,
        email=str(payload.email),
        password=payload.password.get_secret_value(),
    )

@router.get(
    "/me",
    response_model=UserResponse,
)
def get_current_user_endpoint(
    current_user: CurrentUser,
):
    return UserResponse.model_validate(
        current_user
    )

@router.post(
    "/logout",
    response_model=MessageResponse,
)
def logout_endpoint(
    current_user: CurrentUser,
    db: DatabaseSession,
):
    return logout_user(
        db=db,
        user_id=current_user.id,
    )

@router.post(
    "/change-password",
    response_model=MessageResponse,
)
def change_password_endpoint(
    payload: PasswordChange,
    current_user: CurrentUser,
    db: DatabaseSession,
):
    return change_password(
        db=db,
        user_id=current_user.id,
        payload=payload,
    )

@router.post(
    "/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_user_endpoint(
    payload: UserCreate,
    current_user: AdminUser,
    db: DatabaseSession,
):
    return create_user(
        db=db,
        payload=payload,
    )

@router.get(
    "/users",
    response_model=UserListResponse,
)
def list_users_endpoint(
    current_user: AdminUser,
    db: DatabaseSession,
    page: Annotated[
        int,
        Query(ge=1),
    ] = 1,
    page_size: Annotated[
        int,
        Query(ge=1, le=100),
    ] = 20,
    role: UserRole | None = None,
    is_active: bool | None = None,
):
    return list_users(
        db=db,
        page=page,
        page_size=page_size,
        role=role,
        is_active=is_active,
    )

@router.get(
    "/users/{user_id}",
    response_model=UserResponse,
)
def get_user_endpoint(
    user_id: UUID,
    current_user: AdminUser,
    db: DatabaseSession,
):
    return get_user(
        db=db,
        user_id=user_id,
    )

@router.patch(
    "/users/{user_id}/status",
    response_model=UserResponse,
)
def update_user_status_endpoint(
    user_id: UUID,
    payload: UserStatusUpdate,
    current_user: AdminUser,
    db: DatabaseSession,
):
    return update_user_status(
        db=db,
        user_id=user_id,
        is_active=payload.is_active,
        actor_id=current_user.id,
    )

@router.patch(
    "/users/{user_id}/role",
    response_model=UserResponse,
)
def update_user_role_endpoint(
    user_id: UUID,
    payload: UserRoleUpdate,
    current_user: AdminUser,
    db: DatabaseSession,
):
    return update_user_role(
        db=db,
        user_id=user_id,
        role=payload.role,
        actor_id=current_user.id,
    )