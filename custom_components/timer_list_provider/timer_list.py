"""Persistent timer list entity built on core's in-memory implementation."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, override

from homeassistant.components.timer_list import (
    InMemoryTimerListEntity,
    TimerItem,
    TimerStatus,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, STORAGE_VERSION

SAVE_DELAY = 1  # seconds


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the timer list entity for a config entry."""
    async_add_entities([PersistentTimerList(entry)])


class PersistentTimerList(InMemoryTimerListEntity):
    """A user-named timer list whose timers survive restarts."""

    def __init__(self, entry: ConfigEntry) -> None:
        """Initialize the timer list."""
        super().__init__()
        self._attr_unique_id = entry.entry_id
        self._attr_name = entry.title
        self._entry = entry
        self._store: Store[dict[str, Any]] | None = None

    @override
    async def async_added_to_hass(self) -> None:
        """Restore persisted timers, then start saving changes."""
        await super().async_added_to_hass()
        self._store = Store(
            self.hass, STORAGE_VERSION, f"{DOMAIN}.{self._entry.entry_id}"
        )
        data = await self._store.async_load() or {}
        self._restore(data.get("timers", []))
        self.async_on_remove(self.async_subscribe_updates(self._on_update))

    @callback
    def _restore(self, raw_timers: list[dict[str, Any]]) -> None:
        """Rebuild timers from storage, finishing any that ran out meanwhile."""
        now = dt_util.utcnow()
        for raw in raw_timers:
            timer = TimerItem(
                timer_id=raw["timer_id"],
                name=raw["name"],
                status=TimerStatus(raw["status"]),
                created_duration=timedelta(seconds=raw["created_duration"]),
                created_at=dt_util.parse_datetime(raw["created_at"]),
                total_duration=timedelta(seconds=raw["total_duration"]),
                finishes_at=_parse(raw["finishes_at"]),
                paused_remaining=(
                    timedelta(seconds=raw["paused_remaining"])
                    if raw["paused_remaining"] is not None
                    else None
                ),
                ended_at=_parse(raw["ended_at"]),
            )
            self._timers[timer.timer_id] = timer
            if timer.status is TimerStatus.ACTIVE and timer.finishes_at is not None:
                if timer.finishes_at <= now:
                    self._archive(timer, TimerStatus.FINISHED)
                else:
                    self._schedule(timer, timer.finishes_at)
        if raw_timers:
            self.async_write_ha_state()

    @callback
    def _on_update(self, _event: Any) -> None:
        """Persist after any change."""
        if self._store is not None:
            self._store.async_delay_save(self._data_to_save, SAVE_DELAY)

    @callback
    def _data_to_save(self) -> dict[str, Any]:
        return {
            "timers": [
                {
                    "timer_id": t.timer_id,
                    "name": t.name,
                    "status": t.status.value,
                    "created_duration": t.created_duration.total_seconds(),
                    "created_at": t.created_at.isoformat(),
                    "total_duration": t.total_duration.total_seconds(),
                    "finishes_at": t.finishes_at.isoformat() if t.finishes_at else None,
                    "paused_remaining": (
                        t.paused_remaining.total_seconds()
                        if t.paused_remaining is not None
                        else None
                    ),
                    "ended_at": t.ended_at.isoformat() if t.ended_at else None,
                }
                for t in self._timers.values()
            ]
        }


def _parse(value: str | None):
    return dt_util.parse_datetime(value) if value else None
