"""The timer_list entity: a list of dynamic timers."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
import uuid

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    EVENT_TIMER_FINISHED,
    STATE_IDLE,
    STATUS_ACTIVE,
    STATUS_FINISHED,
    STATUS_PAUSED,
    STORAGE_VERSION,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the list entity for a config entry."""
    async_add_entities([TimerListEntity(entry)])


class TimerListEntity(Entity):
    """A list holding any number of independent timers."""

    _attr_should_poll = False
    _attr_icon = "mdi:timer-sand"

    def __init__(self, entry: ConfigEntry) -> None:
        """Initialise the entity."""
        self._attr_unique_id = entry.entry_id
        self._attr_name = entry.title
        self._entry = entry
        # id -> {id, name, duration, status, end (datetime|None), remaining (float|None)}
        self._timers: dict[str, dict[str, Any]] = {}
        self._unsubs: dict[str, CALLBACK_TYPE] = {}
        self._store: Store | None = None

    # ---- lifecycle -------------------------------------------------------

    async def async_added_to_hass(self) -> None:
        """Restore persisted timers."""
        self._store = Store(
            self.hass, STORAGE_VERSION, f"{DOMAIN}.{self._entry.entry_id}"
        )
        data = await self._store.async_load() or {}
        now = dt_util.utcnow()
        expired: list[str] = []
        for raw in data.get("timers", []):
            timer = {
                "id": raw["id"],
                "name": raw["name"],
                "duration": raw["duration"],
                "status": raw["status"],
                "end": dt_util.parse_datetime(raw["end"]) if raw.get("end") else None,
                "remaining": raw.get("remaining"),
            }
            self._timers[timer["id"]] = timer
            if timer["status"] == STATUS_ACTIVE:
                if timer["end"] is None or timer["end"] <= now:
                    expired.append(timer["id"])
                else:
                    self._schedule(timer)
        for timer_id in expired:
            self._finish(timer_id)

    async def async_will_remove_from_hass(self) -> None:
        """Cancel scheduled callbacks."""
        for unsub in self._unsubs.values():
            unsub()
        self._unsubs.clear()

    # ---- state -----------------------------------------------------------

    @property
    def state(self) -> str:
        """Return active / paused / idle."""
        statuses = {t["status"] for t in self._timers.values()}
        if STATUS_ACTIVE in statuses:
            return STATUS_ACTIVE
        if STATUS_PAUSED in statuses:
            return STATUS_PAUSED
        return STATE_IDLE

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose all timers."""
        timers = [
            {
                "id": t["id"],
                "name": t["name"],
                "status": t["status"],
                "duration": t["duration"],
                "finishes_at": t["end"].isoformat() if t["end"] else None,
                "remaining": t["remaining"],
            }
            for t in sorted(
                self._timers.values(),
                key=lambda t: (t["end"] or datetime.max.replace(tzinfo=dt_util.UTC)),
            )
        ]
        active_ends = [
            t["end"] for t in self._timers.values() if t["status"] == STATUS_ACTIVE
        ]
        return {
            "timers": timers,
            "count": len(timers),
            "active_count": sum(t["status"] == STATUS_ACTIVE for t in timers),
            "next_finish": min(active_ends).isoformat() if active_ends else None,
        }

    # ---- services --------------------------------------------------------

    async def async_add_timer(
        self,
        duration: timedelta,
        name: str | None = None,
        timer_id: str | None = None,
    ) -> dict[str, Any]:
        """Add and start a timer."""
        seconds = duration.total_seconds()
        if seconds <= 0:
            raise ServiceValidationError("Duration must be positive")
        timer_id = timer_id or uuid.uuid4().hex[:8]
        if timer_id in self._timers:
            raise ServiceValidationError(f"Timer id '{timer_id}' already exists")
        timer = {
            "id": timer_id,
            "name": name or timer_id,
            "duration": seconds,
            "status": STATUS_ACTIVE,
            "end": dt_util.utcnow() + duration,
            "remaining": None,
        }
        self._timers[timer_id] = timer
        self._schedule(timer)
        await self._async_changed()
        return {"timer_id": timer_id}

    async def async_cancel_timer(self, timer_id: str) -> None:
        """Remove a timer."""
        self._get(timer_id)
        self._unschedule(timer_id)
        del self._timers[timer_id]
        await self._async_changed()

    async def async_pause_timer(self, timer_id: str) -> None:
        """Pause an active timer."""
        timer = self._get(timer_id)
        if timer["status"] != STATUS_ACTIVE:
            raise ServiceValidationError(f"Timer '{timer_id}' is not active")
        self._unschedule(timer_id)
        timer["remaining"] = max((timer["end"] - dt_util.utcnow()).total_seconds(), 0)
        timer["end"] = None
        timer["status"] = STATUS_PAUSED
        await self._async_changed()

    async def async_resume_timer(self, timer_id: str) -> None:
        """Resume a paused timer."""
        timer = self._get(timer_id)
        if timer["status"] != STATUS_PAUSED:
            raise ServiceValidationError(f"Timer '{timer_id}' is not paused")
        timer["end"] = dt_util.utcnow() + timedelta(seconds=timer["remaining"])
        timer["remaining"] = None
        timer["status"] = STATUS_ACTIVE
        self._schedule(timer)
        await self._async_changed()

    async def async_add_time(self, timer_id: str, seconds: float) -> None:
        """Extend (or shorten, if negative) a timer."""
        timer = self._get(timer_id)
        if timer["status"] == STATUS_FINISHED:
            raise ServiceValidationError(f"Timer '{timer_id}' has finished")
        timer["duration"] = max(timer["duration"] + seconds, 0)
        if timer["status"] == STATUS_PAUSED:
            timer["remaining"] = max(timer["remaining"] + seconds, 0)
            await self._async_changed()
            return
        timer["end"] += timedelta(seconds=seconds)
        if timer["end"] <= dt_util.utcnow():
            self._finish(timer_id)
            return
        self._schedule(timer)
        await self._async_changed()

    async def async_clear_finished(self) -> None:
        """Remove all finished timers."""
        for timer_id in [
            t["id"] for t in self._timers.values() if t["status"] == STATUS_FINISHED
        ]:
            del self._timers[timer_id]
        await self._async_changed()

    async def async_clear_all(self) -> None:
        """Remove every timer."""
        for timer_id in list(self._timers):
            self._unschedule(timer_id)
        self._timers.clear()
        await self._async_changed()

    # ---- internals -------------------------------------------------------

    def _get(self, timer_id: str) -> dict[str, Any]:
        try:
            return self._timers[timer_id]
        except KeyError:
            raise ServiceValidationError(f"Unknown timer id '{timer_id}'") from None

    def _schedule(self, timer: dict[str, Any]) -> None:
        self._unschedule(timer["id"])
        timer_id = timer["id"]

        @callback
        def _fire(_now: datetime) -> None:
            self._unsubs.pop(timer_id, None)
            self._finish(timer_id)

        self._unsubs[timer_id] = async_track_point_in_utc_time(
            self.hass, _fire, timer["end"]
        )

    def _unschedule(self, timer_id: str) -> None:
        if unsub := self._unsubs.pop(timer_id, None):
            unsub()

    @callback
    def _finish(self, timer_id: str) -> None:
        timer = self._timers.get(timer_id)
        if timer is None or timer["status"] == STATUS_FINISHED:
            return
        self._unschedule(timer_id)
        timer["status"] = STATUS_FINISHED
        timer["remaining"] = 0
        self.hass.bus.async_fire(
            EVENT_TIMER_FINISHED,
            {
                "entity_id": self.entity_id,
                "timer_id": timer_id,
                "name": timer["name"],
                "duration": timer["duration"],
            },
        )
        self.hass.async_create_task(self._async_changed())

    async def _async_changed(self) -> None:
        """Persist and publish state."""
        self.async_write_ha_state()
        if self._store is not None:
            await self._store.async_save(
                {
                    "timers": [
                        {
                            **t,
                            "end": t["end"].isoformat() if t["end"] else None,
                        }
                        for t in self._timers.values()
                    ]
                }
            )
