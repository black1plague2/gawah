"""L3 owns validated, sealed downtime writes and reads."""
from datetime import date

from ..domain.contracts import Downtime, DowntimeIn


def add_downtime(data: DowntimeIn) -> Downtime:
    raise NotImplementedError("Downtime writes belong to L3")


def list_downtime(station_id: str, day: date) -> list[Downtime]:
    raise NotImplementedError("Downtime reads belong to L3")
