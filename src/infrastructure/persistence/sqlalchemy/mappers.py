from __future__ import annotations

from src.domain.entities.user import User
from src.domain.value_objects.role import Role
from src.infrastructure.persistence.sqlalchemy.models import UserModel


def to_domain(model: UserModel) -> User:
    return User(
        id=model.id,
        username=model.username,
        email=model.email,
        first_name=model.first_name,
        last_name=model.last_name,
        role=Role(model.role),
        active=model.active,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def to_model(user: User) -> UserModel:
    return UserModel(
        id=user.id,
        username=user.username,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        role=user.role.value,
        active=user.active,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def update_model(model: UserModel, user: User) -> UserModel:
    model.username = user.username
    model.email = user.email
    model.first_name = user.first_name
    model.last_name = user.last_name
    model.role = user.role.value
    model.active = user.active
    model.updated_at = user.updated_at
    return model
