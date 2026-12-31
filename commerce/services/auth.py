import uuid
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from commerce.enums import UserRole
from commerce.models.user import User

from commerce.schemas.auth import (
    MessageResponse,
    PasswordChange,
    TokenResponse,
    UserCreate,
    UserListResponse,
    UserResponse,
)

from commerce.security import (
    DUMMY_PASSWORD_HASH,
    create_access_token,
    hash_password,
    verify_password,
)


def _not_found(message: str):

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=message,
    )


def _conflict(message: str):

    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=message,
    )


def _unauthorized():

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid email or password.",
        headers={
            "WWW-Authenticate": "Bearer",
        },
    )


def _normalize_email(email: str) -> str:

    return email.strip().lower()


def _get_user(
    db: Session,
    user_id: UUID,
    lock: bool = False,
) -> User:

    statement = select(User).where(
        User.id == user_id
    )

    if lock:

        statement = statement.with_for_update()

    user = db.scalar(statement)

    if user is None:

        _not_found("User not found.")

    return user


def _get_user_by_email(
    db: Session,
    email: str,
    lock: bool = False,
) -> User | None:

    statement = select(User).where(
        User.email == _normalize_email(email)
    )

    if lock:

        statement = statement.with_for_update()

    return db.scalar(statement)


def _commit_user(
    db: Session,
    user: User,
) -> UserResponse:

    try:

        db.commit()

    except IntegrityError:

        db.rollback()

        _conflict(
            "User operation conflicts with an existing record."
        )

    db.refresh(user)

    return UserResponse.model_validate(user)


def create_user(
    db: Session,
    payload: UserCreate,
) -> UserResponse:

    email = _normalize_email(
        str(payload.email)
    )

    existing_user = _get_user_by_email(
        db,
        email,
    )

    if existing_user is not None:

        _conflict(
            "A user with this email already exists."
        )

    user = User(
        id=uuid.uuid4(),
        full_name=payload.full_name,
        email=email,
        password_hash=hash_password(
            payload.password.get_secret_value()
        ),
        role=payload.role,
        is_active=True,
        token_version=0,
    )

    db.add(user)

    return _commit_user(
        db,
        user,
    )


def authenticate_user(
    db: Session,
    email: str,
    password: str,
) -> TokenResponse:

    if len(password.encode("utf-8")) > 72:
        _unauthorized()

    user = _get_user_by_email(
        db,
        email,
        lock=True,
    )

    stored_hash = (
        user.password_hash
        if user is not None
        else DUMMY_PASSWORD_HASH
    )

    password_valid = verify_password(
        password,
        stored_hash,
    )

    if (
        user is None
        or not password_valid
        or not user.is_active
    ):

        _unauthorized()

    user.last_login_at = datetime.now(
        timezone.utc
    )

    access_token, expires_in = create_access_token(
        user
    )

    db.commit()

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
    )


def get_user(
    db: Session,
    user_id: UUID,
) -> UserResponse:

    user = _get_user(
        db,
        user_id,
    )

    return UserResponse.model_validate(user)


def list_users(
    db: Session,
    page: int = 1,
    page_size: int = 20,
    role: UserRole | None = None,
    is_active: bool | None = None,
) -> UserListResponse:

    filters = []

    if role is not None:

        filters.append(
            User.role == role
        )

    if is_active is not None:

        filters.append(
            User.is_active == is_active
        )

    total = db.scalar(
        select(
            func.count(User.id)
        ).where(*filters)
    ) or 0

    statement = (
        select(User)
        .where(*filters)
        .order_by(
            User.created_at.desc(),
            User.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    users = db.scalars(statement).all()

    return UserListResponse(
        items=[
            UserResponse.model_validate(user)
            for user in users
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def _lock_admin_management(
    db: Session,
) -> None:

    db.scalars(
        select(User.id)
        .where(User.role == UserRole.ADMIN)
        .order_by(User.id)
        .with_for_update()
    ).all()


def _validate_admin_actor(
    db: Session,
    actor_id: UUID,
) -> None:

    actor = db.scalar(
        select(User)
        .where(User.id == actor_id)
        .execution_options(populate_existing=True)
    )

    if (
        actor is None
        or not actor.is_active
        or actor.role != UserRole.ADMIN
    ):

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator permission is required.",
        )


def update_user_status(
    db: Session,
    user_id: UUID,
    is_active: bool,
    actor_id: UUID,
) -> UserResponse:

    _lock_admin_management(db)

    _validate_admin_actor(
        db,
        actor_id,
    )

    user = _get_user(
        db,
        user_id,
        lock=True,
    )

    if user.id == actor_id and not is_active:

        _conflict(
            "You cannot deactivate your own account."
        )

    if user.is_active == is_active:

        return UserResponse.model_validate(user)

    if (
        user.role == UserRole.ADMIN
        and user.is_active
        and not is_active
    ):

        active_admin_count = db.scalar(
            select(func.count(User.id)).where(
                User.role == UserRole.ADMIN,
                User.is_active.is_(True),
            )
        ) or 0

        if active_admin_count <= 1:

            _conflict(
                "The last active administrator cannot be deactivated."
            )

    user.is_active = is_active

    user.token_version += 1

    return _commit_user(
        db,
        user,
    )


def update_user_role(
    db: Session,
    user_id: UUID,
    role: UserRole,
    actor_id: UUID,
) -> UserResponse:

    _lock_admin_management(db)

    _validate_admin_actor(
        db,
        actor_id,
    )

    user = _get_user(
        db,
        user_id,
        lock=True,
    )

    if user.role == role:

        return UserResponse.model_validate(user)

    if user.id == actor_id:

        _conflict(
            "You cannot change your own role."
        )

    if (
        user.role == UserRole.ADMIN
        and user.is_active
        and role != UserRole.ADMIN
    ):

        active_admin_count = db.scalar(
            select(func.count(User.id)).where(
                User.role == UserRole.ADMIN,
                User.is_active.is_(True),
            )
        ) or 0

        if active_admin_count <= 1:

            _conflict(
                "The last active administrator cannot be demoted."
            )

    user.role = role

    user.token_version += 1

    return _commit_user(
        db,
        user,
    )


def change_password(
    db: Session,
    user_id: UUID,
    payload: PasswordChange,
) -> MessageResponse:

    user = _get_user(
        db,
        user_id,
        lock=True,
    )

    current_password = (
        payload.current_password.get_secret_value()
    )

    new_password = (
        payload.new_password.get_secret_value()
    )

    if not user.is_active:

        _unauthorized()

    if (
    len(current_password.encode("utf-8")) > 72
    or not verify_password(
        current_password,
        user.password_hash,
    )
    ):
        _unauthorized()

    if current_password == new_password:

        _conflict(
            "New password must differ from the current password."
        )

    user.password_hash = hash_password(
        new_password
    )

    user.token_version += 1

    db.commit()

    return MessageResponse(
        message=(
            "Password changed successfully. "
            "Please log in again."
        ),
    )


def logout_user(
    db: Session,
    user_id: UUID,
) -> MessageResponse:

    user = _get_user(
        db,
        user_id,
        lock=True,
    )

    user.token_version += 1

    db.commit()

    return MessageResponse(
        message="All active sessions have been revoked.",
    )