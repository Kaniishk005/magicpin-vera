"""Simulated-time clock used by tick and reply processing."""

from __future__ import annotations

from datetime import datetime, timezone

from vera.state import SQLiteState


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class SimulatedClock:
    KEY = "latest_simulated_time"

    def __init__(self, state: SQLiteState):
        self.state = state

    def observe(self, value: datetime) -> datetime:
        observed = as_utc(value)
        current = self.latest()
        if current is None or observed > current:
            self.state.set_runtime_value(self.KEY, observed.isoformat())
            return observed
        return current

    def latest(self) -> datetime | None:
        raw = self.state.get_runtime_value(self.KEY)
        if raw is None:
            return None
        return as_utc(datetime.fromisoformat(raw.replace("Z", "+00:00")))

