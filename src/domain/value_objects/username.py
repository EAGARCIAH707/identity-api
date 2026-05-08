from __future__ import annotations

import re
from dataclasses import dataclass

from src.domain.exceptions import InvalidUsername

_PATTERN = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9_.-]*[a-zA-Z0-9])?$")
_FORBIDDEN_RUNS = ("..", "--", "__", ".-", "-.", "._", "_.", "-_", "_-")


@dataclass(frozen=True, slots=True)
class Username:
    """Username constrained to a public-handle alphabet (3-50 chars)."""

    value: str

    def __post_init__(self) -> None:
        v = self.value
        if not isinstance(v, str):
            raise InvalidUsername("username is required", value=None)
        if len(v) < 3:
            raise InvalidUsername("username must be at least 3 characters", value=v)
        if len(v) > 50:
            raise InvalidUsername("username must be at most 50 characters", value=v)
        if not _PATTERN.match(v):
            raise InvalidUsername(
                "username must contain only letters, digits, '.', '-', '_' "
                "and start/end with a letter or digit",
                value=v,
            )
        for run in _FORBIDDEN_RUNS:
            if run in v:
                raise InvalidUsername(
                    f"username must not contain consecutive '{run}'",
                    value=v,
                )

    def __str__(self) -> str:
        return self.value
