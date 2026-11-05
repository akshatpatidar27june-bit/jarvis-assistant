"""Account, device and sync boundaries.

Milestone 1 ships only local implementations. There is deliberately NO login
UI and NO password handling here: when accounts arrive, sign-in happens in
the system browser against an external identity provider (OIDC + PKCE), which
owns password hashing, Google/Apple sign-in and passkeys. This app will only
ever hold a refresh token, in the OS credential vault.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class SignInMethod(StrEnum):
    EMAIL_PASSWORD = "email_password"  # noqa: S105 - a method name, not a secret
    GOOGLE = "google"
    APPLE = "apple"
    PASSKEY = "passkey"


@dataclass(frozen=True)
class UserProfile:
    """The owner of local data. ``local_id`` exists from day one so data can
    later be attached to a cloud account without rewriting rows."""

    local_id: str
    display_name: str = ""
    account_id: str | None = None  # set once linked to a cloud account
    email: str | None = None

    @property
    def is_signed_in(self) -> bool:
        return self.account_id is not None


@dataclass(frozen=True)
class AccountSession:
    profile: UserProfile
    plan: str = "local"


class AuthService(Protocol):
    def current_session(self) -> AccountSession: ...
    async def sign_in(self, method: SignInMethod) -> AccountSession: ...
    async def sign_out(self) -> None: ...
    def observe(self, callback: Callable[[AccountSession], None]) -> None: ...


@dataclass(frozen=True)
class DeviceIdentity:
    device_id: str
    name: str
    platform: str
    public_key: str  # Ed25519, base64; private half lives in the credential vault


class SyncScope(StrEnum):
    SETTINGS = "settings"
    PREFERENCES = "preferences"
    PLAYBOOKS = "playbooks"
    TASKS = "tasks"
    MEMORY = "memory"
    DEVICES = "devices"


class DataClass(StrEnum):
    """Every persisted record type declares one. SECRET is never synced."""

    SYNCABLE = "syncable"
    LOCAL_ONLY = "local_only"
    SECRET = "secret"  # noqa: S105 - a classification label


class SyncService(Protocol):
    @property
    def enabled_scopes(self) -> frozenset[SyncScope]: ...
    async def sync_now(self) -> None: ...


class AccountsNotAvailableError(Exception):
    """Raised by local-only implementations; never silently pretend to sign in."""
