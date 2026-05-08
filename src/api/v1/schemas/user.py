from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from src.domain.entities.user import User
from src.domain.value_objects.role import Role


class UserCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "username": "jdoe",
                "email": "jane.doe@example.com",
                "first_name": "Jane",
                "last_name": "Doe",
                "role": "user",
                "active": True,
            }
        }
    )

    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailStr
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    role: Role = Role.USER
    active: bool = True


class UserUpdate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"example": {"first_name": "Janet", "active": False}}
    )

    username: str | None = Field(
        default=None, min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$"
    )
    email: EmailStr | None = None
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    role: Role | None = None
    active: bool | None = None


class UserRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "9b9e2f3e-6c7e-4b6a-9c2a-2f1c4d4f9b21",
                "username": "jdoe",
                "email": "jane.doe@example.com",
                "first_name": "Jane",
                "last_name": "Doe",
                "role": "user",
                "active": True,
                "created_at": "2026-05-08T12:00:00Z",
                "updated_at": "2026-05-08T12:00:00Z",
            }
        },
    )

    id: UUID
    username: str
    email: EmailStr
    first_name: str
    last_name: str
    role: Role
    active: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, user: User) -> UserRead:
        return cls(
            id=user.id,
            username=user.username,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            role=user.role,
            active=user.active,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )


class UserList(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "items": [
                    {
                        "id": "9b9e2f3e-6c7e-4b6a-9c2a-2f1c4d4f9b21",
                        "username": "jdoe",
                        "email": "jane.doe@example.com",
                        "first_name": "Jane",
                        "last_name": "Doe",
                        "role": "user",
                        "active": True,
                        "created_at": "2026-05-08T12:00:00Z",
                        "updated_at": "2026-05-08T12:00:00Z",
                    }
                ],
                "total": 1,
                "limit": 50,
                "offset": 0,
            }
        }
    )

    items: list[UserRead]
    total: int
    limit: int
    offset: int


class ErrorResponse(BaseModel):
    detail: str
    code: str | None = None
