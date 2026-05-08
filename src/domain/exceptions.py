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
    """Raised when invariants on a User are violated."""
