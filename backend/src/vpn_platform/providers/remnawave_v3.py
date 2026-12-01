"""Remnawave v3 adapter; not wired to production until migration is verified."""

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any
from uuid import UUID

from vpn_platform.domain.vpn_provider import ProviderError, ProviderUser, ProvisionUser, UsagePoint
from vpn_platform.providers.remnawave import RemnawaveNotFound, RemnawaveProvider


def _numeric_id(provider_id: str) -> int:
    if not provider_id.isascii() or not provider_id.isdigit() or int(provider_id) <= 0:
        raise ProviderError("Remnawave v3 requires a positive numeric user ID")
    return int(provider_id)


class RemnawaveV3Provider(RemnawaveProvider):
    """Use numeric user identifiers while retaining the application's string type."""

    @staticmethod
    def _map_user(value: Any) -> ProviderUser:
        if not isinstance(value, dict) or type(value.get("id")) is not int or value["id"] <= 0:
            raise ProviderError("Remnawave v3 user document has no numeric ID")
        return RemnawaveProvider._map_user({**value, "uuid": str(value["id"])})

    async def update_user(self, provider_id: str, user: ProvisionUser) -> ProviderUser:
        payload = self._payload(user)
        payload["id"] = _numeric_id(provider_id)
        return self._map_user(await self._request("PATCH", "/api/users", json=payload))

    async def _patch(self, provider_id: str, fields: Mapping[str, Any]) -> None:
        await self._request("PATCH", "/api/users", json={"id": _numeric_id(provider_id), **fields})

    async def _get_user(self, provider_id: str) -> Mapping[str, Any]:
        try:
            UUID(provider_id)
        except ValueError:
            pass
        else:
            # A UUID retained after migration denotes a panel user that was
            # already absent. Never turn it into a different v3 account.
            raise RemnawaveNotFound("Legacy Remnawave user no longer exists")
        return await super()._get_user(str(_numeric_id(provider_id)))

    async def get_usage_history(
        self, provider_id: str, start: date, end: date
    ) -> Sequence[UsagePoint]:
        if end < start:
            raise ValueError("usage history end cannot be before start")
        try:
            UUID(provider_id)
        except ValueError:
            return await super().get_usage_history(str(_numeric_id(provider_id)), start, end)
        # Unmapped legacy accounts have no series in the v3 panel.
        return []

    async def revoke_device(self, provider_id: str, hardware_id: str) -> None:
        user_id = _numeric_id(provider_id)
        devices = await self.get_devices(provider_id)
        if any(device.hardware_id == hardware_id for device in devices):
            await self._request("POST", f"/api/users/{user_id}/actions/revoke")
            await self._request(
                "POST", "/api/hwid/devices/delete", json={"userId": user_id, "hwid": hardware_id}
            )
        result = await self._request(
            "POST", "/api/connections/drop",
            json={"dropBy": {"by": "userIds", "userIds": [user_id]},
                  "targetNodes": {"target": "allNodes"}},
        )
        if not isinstance(result, Mapping) or result.get("eventSent") is not True:
            raise ProviderError("Remnawave did not acknowledge the connection drop")
