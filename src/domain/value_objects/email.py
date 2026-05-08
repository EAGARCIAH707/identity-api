from __future__ import annotations

from dataclasses import dataclass

from email_validator import EmailNotValidError, validate_email

from src.domain.exceptions import InvalidEmail


@dataclass(frozen=True, slots=True)
class Email:
    """RFC-5322 validated email, normalized (lowercased domain)."""

    value: str

    def __post_init__(self) -> None:
        raw = self.value
        if not isinstance(raw, str) or not raw.strip():
            raise InvalidEmail("email is required", value=raw if isinstance(raw, str) else None)
        try:
            result = validate_email(raw, check_deliverability=False)
        except EmailNotValidError as exc:
            raise InvalidEmail(str(exc), value=raw) from exc
        object.__setattr__(self, "value", result.normalized)

    def __str__(self) -> str:
        return self.value
