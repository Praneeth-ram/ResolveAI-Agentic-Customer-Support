import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import jwt

import bcrypt

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)

from commerce.models.user import User
from commerce.schemas.auth import TokenPayload


JWT_ALGORITHM = "HS256"


class SecuritySettings(BaseSettings):

    model_config = SettingsConfigDict(
        env_prefix="NOVACART_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    jwt_secret_key: SecretStr

    jwt_access_token_expire_minutes: int = Field(
        default=30,
        ge=5,
        le=120,
    )

    jwt_issuer: str = "novacart"

    jwt_audience: str = "novacart-api"

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_secret_key(cls, value: SecretStr):

        if len(value.get_secret_value()) < 32:
            raise ValueError(
                "JWT secret must contain at least 32 characters."
            )

        return value


@lru_cache
def get_security_settings() -> SecuritySettings:

    return SecuritySettings()

BCRYPT_ROUNDS = 12


def hash_password(password: str) -> str:

    password_bytes = password.encode("utf-8")

    if len(password_bytes) > 72:
        raise ValueError(
            "Password must not exceed 72 bytes."
        )

    salt = bcrypt.gensalt(
        rounds=BCRYPT_ROUNDS
    )

    hashed_password = bcrypt.hashpw(
        password_bytes,
        salt,
    )

    return hashed_password.decode("utf-8")


def verify_password(
    plain_password: str,
    password_hash: str,
) -> bool:

    password_bytes = plain_password.encode("utf-8")

    if len(password_bytes) > 72:
        return False

    try:

        return bcrypt.checkpw(
            password_bytes,
            password_hash.encode("utf-8"),
        )

    except ValueError:

        return False


DUMMY_PASSWORD_HASH = hash_password(
    uuid.uuid4().hex
)


def create_access_token(
    user: User,
) -> tuple[str, int]:

    settings = get_security_settings()

    now = datetime.now(timezone.utc)

    expires_in = (
        settings.jwt_access_token_expire_minutes * 60
    )

    expires_at = now + timedelta(
        seconds=expires_in
    )

    payload = {
        "sub": str(user.id),
        "ver": user.token_version,
        "iat": now,
        "exp": expires_at,
        "jti": str(uuid.uuid4()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "token_type": "access",
    }

    access_token = jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=JWT_ALGORITHM,
    )

    return access_token, expires_in


def decode_access_token(
    token: str,
) -> TokenPayload:

    settings = get_security_settings()

    payload = jwt.decode(
        token,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=[JWT_ALGORITHM],
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
        options={
            "require": [
                "sub",
                "ver",
                "iat",
                "exp",
                "jti",
                "iss",
                "aud",
                "token_type",
            ],
        },
    )

    token_payload = TokenPayload.model_validate(
        payload
    )

    if token_payload.token_type != "access":

        raise jwt.InvalidTokenError(
            "Invalid token type."
        )

    return token_payload