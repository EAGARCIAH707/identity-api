from __future__ import annotations

from uuid import UUID


class DomainError(Exception):
    """Base class for domain-level exceptions."""


class UserNotFound(DomainError):
    def __init__(self, user_id: UUID) -> None:
        super().__init__(f"User with id {user_id} not found")
        self.user_id = user_id


class UsernameAlreadyExists(DomainError):
    def __init__(self, username: str) -> None:
        super().__init__(f"Username '{username}' is already taken")
        self.username = username


class EmailAlreadyExists(DomainError):
    def __init__(self, email: str) -> None:
        super().__init__(f"Email '{email}' is already registered")
        self.email = email


class InvalidUserData(DomainError):
    """Raised when invariants on a User are violated.

    Carries optional ``field`` and ``value`` so the API layer can render a
    structured 422 payload (per-field error) instead of a free-form string.
    """

    def __init__(
        self,
        message: str,
        *,
        field: str | None = None,
        value: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.field = field
        self.value = value


class InvalidEmail(InvalidUserData):
    def __init__(
        self,
        message: str,
        *,
        value: str | None = None,
        field: str | None = None,
    ) -> None:
        super().__init__(message, field=field or "email", value=value)


class InvalidUsername(InvalidUserData):
    def __init__(
        self,
        message: str,
        *,
        value: str | None = None,
        field: str | None = None,
    ) -> None:
        super().__init__(message, field=field or "username", value=value)
