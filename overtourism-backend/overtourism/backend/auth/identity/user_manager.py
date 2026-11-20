# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from overtourism.backend.auth.identity.users import User, UserRepository, UserRole


class UserManager:
    def __init__(self, repository: UserRepository) -> None:
        self._repository = repository

    def list_users(self, territory: str | None = None) -> list[User]:
        users = self._repository.load_users()
        if territory is not None:
            users = [user for user in users if territory in user.territories]
        return sorted(users, key=lambda user: user.identifier)

    def get_active_user_by_subject(self, subject: str) -> User | None:
        normalized_subject = subject.strip()
        user = self._repository.load_user_by_subject(normalized_subject)
        return user if user is not None and user.is_active else None

    def claim_user_by_identifier(self, identifier: str, subject: str) -> User | None:
        normalized_identifier = identifier.strip().casefold()
        normalized_subject = subject.strip()
        if not normalized_identifier or not normalized_subject:
            return None

        self._repository.bind_subject_if_unlinked(
            normalized_identifier,
            normalized_subject,
        )
        return self.get_active_user_by_subject(normalized_subject)

    def create_user(
        self,
        *,
        identifier: str,
        role: UserRole,
        territories: Iterable[str],
    ) -> User:
        normalized_identifier = identifier.strip().casefold()
        if not normalized_identifier:
            raise ValueError("User identifier must not be empty")

        normalized_role = UserRole(role)
        normalized_territories = self._normalize_territories(territories)
        self._validate_territories(normalized_role, normalized_territories)
        now = datetime.now(UTC)
        user = User(
            user_id=uuid4().hex,
            identifier=normalized_identifier,
            subject=None,
            role=normalized_role,
            is_active=True,
            territories=normalized_territories,
            created_at=now,
            updated_at=now,
        )
        self._repository.save_user(user)
        return user

    def create_first_admin(self, identifier: str) -> User:
        normalized_identifier = identifier.strip().casefold()
        if not normalized_identifier:
            raise ValueError("User identifier must not be empty")

        now = datetime.now(UTC)
        user = User(
            user_id=uuid4().hex,
            identifier=normalized_identifier,
            subject=None,
            role=UserRole.ADMIN,
            is_active=True,
            territories=frozenset(),
            created_at=now,
            updated_at=now,
        )
        if not self._repository.create_first_admin_if_empty(user):
            raise ValueError("The user registry is not empty")
        return user

    def update_user(
        self,
        user_id: str,
        *,
        role: UserRole | None = None,
        territories: Iterable[str] | None = None,
        is_active: bool | None = None,
    ) -> User:
        current_user = self._repository.load_user(user_id)
        if current_user is None:
            raise KeyError(f"User '{user_id}' not found")

        updated_role = current_user.role if role is None else UserRole(role)
        if territories is None:
            updated_territories = (
                frozenset()
                if updated_role is UserRole.ADMIN
                else current_user.territories
            )
        else:
            updated_territories = self._normalize_territories(territories)
        self._validate_territories(updated_role, updated_territories)

        updated_user = replace(
            current_user,
            role=updated_role,
            territories=updated_territories,
            is_active=(current_user.is_active if is_active is None else is_active),
            updated_at=datetime.now(UTC),
        )
        self._repository.save_user(updated_user)
        return updated_user

    def deactivate_user(self, user_id: str) -> User:
        return self.update_user(user_id, is_active=False)

    def _normalize_territories(
        self,
        territories: Iterable[str],
    ) -> frozenset[str]:
        normalized = (territory.strip() for territory in territories)
        return frozenset(territory for territory in normalized if territory)

    def _validate_territories(
        self,
        role: UserRole,
        territories: frozenset[str],
    ) -> None:
        if role is UserRole.ADMIN and territories:
            raise ValueError("Admin users must not have territory assignments")
        if role is UserRole.MULTIEDITOR and not territories:
            raise ValueError("Multieditor users require at least one territory")
