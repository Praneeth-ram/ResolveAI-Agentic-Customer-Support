from datetime import datetime
from uuid import UUID
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)
from commerce.enums import UserRole

class UserCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    full_name: str = Field(
        min_length=2,
        max_length=150,
    )

    email: EmailStr
    password: SecretStr
    role: UserRole

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr):
        password = value.get_secret_value()
        if len(password) < 12:
            raise ValueError(
                "Password must contain at least 12 characters."
            )
        if len(password.encode("utf-8")) > 72:
            raise ValueError(
                "Password must not exceed 72 bytes."
            )
        return value

class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    full_name: str
    email: EmailStr
    role: UserRole
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime

class UserListResponse(BaseModel):
    items: list[UserResponse]
    total: int
    page: int
    page_size: int

class UserStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool

class UserRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: UserRole

class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: SecretStr
    new_password: SecretStr

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, value: SecretStr):
        password = value.get_secret_value()
        if not 12 <= len(password) <= 128:
            raise ValueError(
                "Password must contain 12 to 128 characters."
            )
        return value

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int

class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: SecretStr

class TokenPayload(BaseModel):
    sub: UUID
    ver: int
    exp: int
    iat: int
    jti: UUID
    iss: str
    aud: str
    token_type: str

class MessageResponse(BaseModel):
    message: str