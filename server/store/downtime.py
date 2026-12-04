"""L3 owns validated, sealed downtime writes and reads."""
from datetime import date

from ..domain.contracts import Downtime, DowntimeIn
from . import db, events


def add_downtime(data: DowntimeIn) -> Downtime:
    return Downtime.model_validate(db.add_downtime(data))


def list_downtime(station_id: str, day: date) -> list[Downtime]:
    start, end = events.day_bounds(day, day)
    return [Downtime.model_validate(row) for row in db.query(
        "SELECT * FROM downtime WHERE station_id = ? AND created_at >= ? AND created_at < ? ORDER BY id",
        (station_id, start, end))]
