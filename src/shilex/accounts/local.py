"""Local-only implementations used until a cloud backend exists."""

from __future__ import annotations

import platform
import socket
from collections.abc import Callable

from shilex.accounts.contracts import (
    AccountSession,
    AccountsNotAvailableError,
    DeviceIdentity,
    SignInMethod,
    SyncScope,
    UserProfile,
)
from shilex.core.ids import new_id
from shilex.storage.repositories import MetaStore

_PROFILE_KEY = "profile.local_id"
_DEVICE_KEY = "device.id"


class LocalOnlyAuthService:
    def __init__(self, meta: MetaStore, display_name: Callable[[], str]) -> None:
        local_id = meta.get_sync(_PROFILE_KEY)
        if local_id is None:
            local_id = new_id("usr")
            meta.set_sync(_PROFILE_KEY, local_id)
        self._local_id = local_id
        self._display_name = display_name

    def current_session(self) -> AccountSession:
        return AccountSession(UserProfile(self._local_id, self._display_name()))

    async def sign_in(self, method: SignInMethod) -> AccountSession:
        raise AccountsNotAvailableError("Accounts are not available in this version.")

    async def sign_out(self) -> None:
        return None

    def observe(self, callback: Callable[[AccountSession], None]) -> None:
        return None


def load_device_identity(meta: MetaStore) -> DeviceIdentity:
    """Stable per-install device id. Key pair generation arrives with pairing."""
    device_id = meta.get_sync(_DEVICE_KEY)
    if device_id is None:
        device_id = new_id("dev")
        meta.set_sync(_DEVICE_KEY, device_id)
    return DeviceIdentity(
        device_id=device_id,
        name=socket.gethostname().split(".")[0],
        platform=f"{platform.system()} {platform.machine()}",
        public_key="",
    )


class NoopSyncService:
    @property
    def enabled_scopes(self) -> frozenset[SyncScope]:
        return frozenset()

    async def sync_now(self) -> None:
        return None
