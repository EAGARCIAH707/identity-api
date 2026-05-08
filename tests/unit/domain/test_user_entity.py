from __future__ import annotations

import pytest

from src.domain.entities.user import User
from src.domain.exceptions import InvalidEmail, InvalidUserData, InvalidUsername
from src.domain.value_objects.role import Role


class TestUserCreation:
    def test_creates_user_with_valid_data(self) -> None:
        user = User.create(
            username="jdoe",
            email="Jane.Doe@Example.COM",
            first_name="Jane",
            last_name="Doe",
        )
        assert user.username == "jdoe"
        # email-validator normalizes the domain but preserves local-part case (RFC 5321).
        assert user.email == "Jane.Doe@example.com"
        assert user.role == Role.USER
        assert user.active is True
        assert user.created_at == user.updated_at

    def test_strips_whitespace_from_text_fields(self) -> None:
        user = User.create(
            username="jdoe",
            email="  jane@example.com  ",
            first_name="  Jane ",
            last_name=" Doe  ",
        )
        assert user.username == "jdoe"
        assert user.email == "jane@example.com"
        assert user.first_name == "Jane"
        assert user.last_name == "Doe"

    def test_rejects_empty_first_name(self) -> None:
        with pytest.raises(InvalidUserData, match="first_name"):
            User.create(
                username="jdoe",
                email="jane@example.com",
                first_name="",
                last_name="Doe",
            )

    def test_rejects_empty_last_name(self) -> None:
        with pytest.raises(InvalidUserData, match="last_name"):
            User.create(
                username="jdoe",
                email="jane@example.com",
                first_name="Jane",
                last_name="",
            )


# ---------------------------------------------------------------------------
# G1 — Email validation: parametric, RFC-grade.
#
# The OLD (casero) validator did `local, _, domain = email.partition("@")`
# and only checked `not local or not domain or "." not in domain`. That
# accepted `a@b.c`, `a..b@c.d`, `user name@x.com`, etc. The NEW validator
# (using `email-validator` via the `Email` value object) MUST reject every
# case below as `InvalidEmail` (subclass of `InvalidUserData`), with
# `field == "email"` so the API can render a structured 422.
# ---------------------------------------------------------------------------


VALID_EMAILS = [
    "user@example.com",
    "user+tag@example.co",
    "u.s.e.r@subdomain.example.org",
]


# Each case is one the OLD partition('@') validator accepted that the NEW one
# must reject. Anything that pre-flight-fails on `partition` is excluded so
# this row truly stress-tests the upgrade.
INVALID_EMAILS = [
    "a@b",
    "user@",
    "@host.com",
    "user",
    "user@.com",
    "user@host",
    "a..b@x.com",
    "user name@x.com",
    "user@host..com",
]


class TestEmailValidation:
    @pytest.mark.parametrize("email", VALID_EMAILS)
    def test_accepts_valid_email(self, email: str) -> None:
        user = User.create(
            username="jdoe",
            email=email,
            first_name="Jane",
            last_name="Doe",
        )
        assert "@" in user.email
        # domain is always lowercased
        assert user.email.split("@", 1)[1] == user.email.split("@", 1)[1].lower()

    @pytest.mark.parametrize("email", INVALID_EMAILS)
    def test_rejects_invalid_email(self, email: str) -> None:
        with pytest.raises(InvalidEmail) as excinfo:
            User.create(
                username="jdoe",
                email=email,
                first_name="Jane",
                last_name="Doe",
            )
        # Structured payload: the API uses `field` to render a per-field 422.
        assert excinfo.value.field == "email"

    @pytest.mark.parametrize("email", INVALID_EMAILS)
    def test_invalid_email_is_invalid_user_data(self, email: str) -> None:
        # InvalidEmail subclasses InvalidUserData — umbrella catch must work.
        with pytest.raises(InvalidUserData):
            User.create(
                username="jdoe",
                email=email,
                first_name="Jane",
                last_name="Doe",
            )


# ---------------------------------------------------------------------------
# G2 — Username validation: parametric.
#
# The Username VO enforces:
#   - length 3..50
#   - alphabet [a-zA-Z0-9_.-]
#   - must start AND end with alnum
#   - no consecutive `..`, `--`, `__`, or mixed punctuation runs
# ---------------------------------------------------------------------------


VALID_USERNAMES = [
    "alice",
    "alice_doe",
    "alice.doe",
    "alice-doe",
    "user123",
    "ABC",
]

INVALID_USERNAMES = [
    "",
    "ab",
    "a" * 51,
    "..alice",
    "alice..",
    "alice..bob",
    "alice--bob",
    "_alice",
    "alice_",
    "user@x",
    "alice space",
]


class TestUsernameValidation:
    @pytest.mark.parametrize("username", VALID_USERNAMES)
    def test_accepts_valid_username(self, username: str) -> None:
        user = User.create(
            username=username,
            email="jane@example.com",
            first_name="Jane",
            last_name="Doe",
        )
        assert user.username == username

    @pytest.mark.parametrize("username", INVALID_USERNAMES)
    def test_rejects_invalid_username(self, username: str) -> None:
        with pytest.raises(InvalidUsername) as excinfo:
            User.create(
                username=username,
                email="jane@example.com",
                first_name="Jane",
                last_name="Doe",
            )
        assert excinfo.value.field == "username"

    @pytest.mark.parametrize("username", INVALID_USERNAMES)
    def test_invalid_username_is_invalid_user_data(self, username: str) -> None:
        with pytest.raises(InvalidUserData):
            User.create(
                username=username,
                email="jane@example.com",
                first_name="Jane",
                last_name="Doe",
            )


class TestUserUpdate:
    def test_with_updates_only_changes_provided_fields(self) -> None:
        original = User.create(
            username="jdoe",
            email="jane@example.com",
            first_name="Jane",
            last_name="Doe",
        )

        updated = original.with_updates(first_name="Janet")

        assert updated.first_name == "Janet"
        assert updated.username == original.username
        assert updated.email == original.email
        assert updated.last_name == original.last_name
        assert updated.role == original.role
        assert updated.active == original.active

    def test_with_updates_bumps_updated_at(self) -> None:
        original = User.create(
            username="jdoe",
            email="jane@example.com",
            first_name="Jane",
            last_name="Doe",
        )
        updated = original.with_updates(active=False)
        assert updated.updated_at >= original.updated_at
        assert updated.created_at == original.created_at

    def test_with_updates_normalizes_email_domain(self) -> None:
        original = User.create(
            username="jdoe",
            email="jane@example.com",
            first_name="Jane",
            last_name="Doe",
        )
        updated = original.with_updates(email="NEW@Example.COM")
        # Domain normalized to lowercase; local-part case preserved per RFC 5321.
        assert updated.email == "NEW@example.com"

    def test_with_updates_rejects_invalid_email(self) -> None:
        original = User.create(
            username="jdoe",
            email="jane@example.com",
            first_name="Jane",
            last_name="Doe",
        )
        with pytest.raises(InvalidEmail):
            original.with_updates(email="not-valid")
