from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from vpn_platform.core.config import Settings
from vpn_platform.db.models import Subscription, SubscriptionStatus, VpnAccount, VpnDevice
from vpn_platform.domain.vpn_provider import ProviderError, ProvisionUser, UsagePoint, VPNProvider
from vpn_platform.providers.remnawave import RemnawaveNotFound


async def usage_baseline(
    db: AsyncSession, provider: VPNProvider, subscription: Subscription
) -> dict[str, int]:
    ids = list(
        (
            await db.scalars(
                select(VpnAccount.provider_user_id).where(
                    VpnAccount.subscription_id == subscription.id
                )
            )
        ).all()
    )
    result = {}
    for device in await device_rows(db, subscription):
        if device.provider_user_id and device.final_usage_bytes is not None:
            result[device.provider_user_id] = device.final_usage_bytes
        elif device.provider_user_id:
            ids.append(device.provider_user_id)
    for provider_id in set(ids):
        try:
            result[provider_id] = (await provider.get_usage(provider_id)).used_bytes
        except RemnawaveNotFound:
            continue  # Deleted credentials have no future traffic.
    return result


async def device_rows(db: AsyncSession, subscription: Subscription) -> list[VpnDevice]:
    return list(
        (
            await db.scalars(
                select(VpnDevice)
                .where(VpnDevice.subscription_id == subscription.id)
                .order_by(VpnDevice.created_at)
            )
        ).all()
    )


async def archive_device(provider: VPNProvider, device: VpnDevice) -> None:
    provider_id = device.provider_user_id
    if not provider_id:
        raise ProviderError("Device credential has no provider ID")
    await provider.disable_user(provider_id)
    await provider.drop_connections(provider_id)
    total = await provider.get_usage(provider_id)
    day = device.created_at.date()
    end = datetime.now(UTC).date()
    history = {}
    while day <= end:
        stop = min(end, day + timedelta(days=27))
        for point in await provider.get_usage_history(provider_id, day, stop):
            history[point.usage_date.isoformat()] = point.used_bytes
        day = stop + timedelta(days=1)
    device.daily_usage_archive = history
    device.final_usage_bytes = total.used_bytes


async def delete_archived_device(provider: VPNProvider, device: VpnDevice) -> None:
    if (
        device.final_usage_bytes is None
        or device.daily_usage_archive is None
        or not device.provider_user_id
    ):
        raise ProviderError("Device usage must be archived before deletion")
    try:
        await provider.delete_user(device.provider_user_id)
    except RemnawaveNotFound:
        pass
    device.status = "revoked"


RETRY_MINUTES = (1, 5, 15, 60, 360, 1440)


def retry_due(device: VpnDevice) -> bool:
    return device.revoke_retry_at is None or device.revoke_retry_at.replace(
        tzinfo=UTC
    ) <= datetime.now(UTC)


async def advance_revocation(
    provider: VPNProvider, device: VpnDevice, subscription: Subscription
) -> None:
    """Perform one durable phase while the caller owns the device row lock."""
    if device.status != "revoking" or not retry_due(device):
        return
    try:
        if not device.provider_user_id:
            settings = Settings()
            remote = await provider.create_user(
                ProvisionUser(
                    external_key=f"device:{device.id}",
                    username=f"dev_{device.id.hex}",
                    expire_at=subscription.expires_at,
                    traffic_limit_bytes=0,
                    device_limit=1,
                    external_squad_id=settings.REMNAWAVE_DEVICE_EXTERNAL_SQUAD_UUID,
                    server_group_ids=settings.default_squad_uuids or subscription.server_groups,
                ),
                idempotency_key=f"device:{device.id}",
            )
            device.provider_user_id = remote.provider_id
        if device.final_usage_bytes is None:
            await archive_device(provider, device)
        else:
            await delete_archived_device(provider, device)
    except ProviderError:
        failures = device.revoke_failures or 0
        delay = RETRY_MINUTES[min(failures, len(RETRY_MINUTES) - 1)]
        device.revoke_failures = failures + 1
        device.revoke_retry_at = datetime.now(UTC) + timedelta(minutes=delay)
        logging.getLogger(__name__).warning(
            "Device removal deferred for %s minutes (device %s)", delay, device.id
        )
    else:
        device.revoke_retry_at = None
        device.revoke_failures = 0


async def retry_device_removals(
    factory: async_sessionmaker[AsyncSession], provider: VPNProvider
) -> None:
    async with factory() as db:
        ids = list(
            await db.scalars(
                select(VpnDevice.id)
                .where(
                    VpnDevice.status == "revoking",
                    or_(
                        VpnDevice.revoke_retry_at.is_(None),
                        VpnDevice.revoke_retry_at <= datetime.now(UTC),
                    ),
                )
                .order_by(VpnDevice.revoke_retry_at.asc().nullsfirst(), VpnDevice.id)
                .limit(10)
            )
        )
    for device_id in ids:
        async with factory() as db:
            device = await db.get(VpnDevice, device_id, with_for_update={"skip_locked": True})
            if device is None or device.status != "revoking" or not retry_due(device):
                continue
            subscription = await db.get(Subscription, device.subscription_id)
            if subscription is not None:
                await advance_revocation(provider, device, subscription)
                await db.commit()


async def sync_device_access(
    db: AsyncSession, provider: VPNProvider, subscription: Subscription
) -> None:
    """Retry terminal revocation and propagate business expiry to every device."""
    if not subscription.isolated_devices:
        return
    parents = (
        await db.scalars(
            select(VpnAccount)
            .join(Subscription, VpnAccount.subscription_id == Subscription.id)
            .where(Subscription.user_id == subscription.user_id)
        )
    ).all()
    for parent in parents:
        # Legacy credentials must never revive after renewal or an admin grant.
        await provider.disable_user(parent.provider_user_id)
        await provider.drop_connections(parent.provider_user_id)
    occupied = 0
    for device in await device_rows(db, subscription):
        if device.status == "revoked":
            continue
        if device.status in {"active", "pending", "limited"}:
            occupied += 1
        if not device.provider_user_id:
            continue
        if device.status == "revoking":
            continue
        allowed = (
            device.status in {"active", "limited"}
            and occupied <= subscription.device_limit
            and subscription.status == SubscriptionStatus.ACTIVE
            and subscription.expires_at > datetime.now(UTC)
            and (subscription.traffic_limit_bytes == 0 or bool(subscription.access_policy))
        )
        if not allowed:
            await provider.disable_user(device.provider_user_id)
            await provider.drop_connections(device.provider_user_id)
            if device.status in {"active", "limited"}:
                device.status = "limited"
            continue
        remote = await provider.get_subscription_info(device.provider_user_id)
        if int(remote.expire_at.timestamp()) != int(subscription.expires_at.timestamp()):
            await provider.set_expiry(device.provider_user_id, subscription.expires_at)
        await provider.enable_user(device.provider_user_id)
        device.status = "active"


async def subscription_history(
    db: AsyncSession,
    provider: VPNProvider,
    subscription: Subscription,
    parent: VpnAccount,
    start: date,
    end: date,
) -> list[UsagePoint]:
    totals: dict[date, int] = defaultdict(int)
    ids = [parent.provider_user_id]
    if subscription.isolated_devices:
        # Include prior subscription periods after a renewal, without overwriting
        # the user's daily totals with one device's samples.
        ids = list(
            (
                await db.scalars(
                    select(VpnAccount.provider_user_id)
                    .join(Subscription, VpnAccount.subscription_id == Subscription.id)
                    .where(Subscription.user_id == subscription.user_id)
                )
            ).all()
        )
        device_ids = list(
            (
                await db.scalars(
                    select(VpnDevice)
                    .join(Subscription, VpnDevice.subscription_id == Subscription.id)
                    .where(
                        Subscription.user_id == subscription.user_id,
                        VpnDevice.provider_user_id.is_not(None),
                    )
                )
            ).all()
        )
        for device in device_ids:
            if device.daily_usage_archive is None:
                if device.provider_user_id:
                    ids.append(device.provider_user_id)
                continue
            for key, amount in device.daily_usage_archive.items():
                day = date.fromisoformat(key)
                if start <= day <= end:
                    totals[day] += amount
    for provider_id in set(ids):
        for point in await provider.get_usage_history(provider_id, start, end):
            totals[point.usage_date] += point.used_bytes
    return [UsagePoint(usage_date=day, used_bytes=value) for day, value in sorted(totals.items())]


async def device_reconcile_loop(
    factory: async_sessionmaker[AsyncSession], provider: VPNProvider
) -> None:
    while True:
        try:
            await retry_device_removals(factory, provider)
            async with factory() as db:
                ids = list(
                    (
                        await db.scalars(
                            select(Subscription.id).where(Subscription.isolated_devices.is_(True))
                        )
                    ).all()
                )
            for subscription_id in ids:
                async with factory() as db:
                    subscription = await db.get(Subscription, subscription_id, with_for_update=True)
                    if subscription is None:
                        continue
                    try:
                        await sync_device_access(db, provider, subscription)
                        await db.commit()
                    except ProviderError:
                        await db.rollback()
                        logging.getLogger(__name__).warning("Device access reconciliation pending")
        except asyncio.CancelledError:
            raise
        except Exception:
            logging.getLogger(__name__).exception("Device reconciliation failed")
        await asyncio.sleep(60)
