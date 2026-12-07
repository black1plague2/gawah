"""L3 owns validated, sealed downtime writes and reads."""
from datetime import date

from ..domain.contracts import Downtime, DowntimeIn
from ..tenancy import DEFAULT_FACTORY
from . import db, events


def add_downtime(data: DowntimeIn, factory_id: str = DEFAULT_FACTORY) -> Downtime:
    return Downtime.model_validate(db.add_downtime(data, factory_id))


def list_downtime(station_id: str, day: date, factory_id: str = DEFAULT_FACTORY) -> list[Downtime]:
    start, end = events.day_bounds(day, day)
    return [Downtime.model_validate(row) for row in db.query(
        "SELECT * FROM downtime WHERE factory_id = ? AND station_id = ? AND created_at >= ? AND created_at < ? "
        "ORDER BY id", (factory_id, station_id, start, end))]
