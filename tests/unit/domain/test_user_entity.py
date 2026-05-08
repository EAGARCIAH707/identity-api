from __future__ import annotations

import pytest

from src.domain.entities.user import User
from src.domain.exceptions import InvalidUserData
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
        assert user.email == "jane.doe@example.com"
        assert user.role == Role.USER
        assert user.active is True
        assert user.created_at == user.updated_at

    def test_strips_whitespace_from_text_fields(self) -> None:
        user = User.create(
            username="  jdoe  ",
            email="  jane@example.com  ",
            first_name="  Jane ",
            last_name=" Doe  ",
        )
        assert user.username == "jdoe"
        assert user.first_name == "Jane"
        assert user.last_name == "Doe"

    @pytest.mark.parametrize("username", ["", "ab"])
    def test_rejects_short_username(self, username: str) -> None:
        with pytest.raises(InvalidUserData, match="username"):
            User.create(
                username=username,
                email="jane@example.com",
                first_name="Jane",
                last_name="Doe",
            )

    def test_rejects_too_long_username(self) -> None:
        with pytest.raises(InvalidUserData, match="username"):
            User.create(
                username="x" * 51,
                email="jane@example.com",
                first_name="Jane",
                last_name="Doe",
            )

    @pytest.mark.parametrize("email", ["nope", "no@dot", "@example.com"])
    def test_rejects_invalid_email(self, email: str) -> None:
        with pytest.raises(InvalidUserData, match="email"):
            User.create(
                username="jdoe",
                email=email,
                first_name="Jane",
                last_name="Doe",
            )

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

    def test_with_updates_lowercases_email(self) -> None:
        original = User.create(
            username="jdoe",
            email="jane@example.com",
            first_name="Jane",
            last_name="Doe",
        )
        updated = original.with_updates(email="NEW@Example.COM")
        assert updated.email == "new@example.com"
