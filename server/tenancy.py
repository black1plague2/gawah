"""Which factory a request belongs to.

The accounts middleware sets `request.state.factory_id` after sign-in. Until then, and for the hackathon demo,
everything belongs to the factory called "default". Every query in the register engine filters by this value.
Works on a WebSocket too: both are Starlette connections with a `.state`.
"""
DEFAULT_FACTORY = "default"


def current_factory_id(request) -> str:
    return getattr(request.state, "factory_id", None) or DEFAULT_FACTORY


def current_user_id(request) -> str | None:
    """The signed-in person, when the accounts middleware has set one."""
    value = getattr(request.state, "user_id", None)
    return str(value) if value else None


def legacy_station(request, station_id: str):
    """A station from server/domain/stations.json (the original production stations). They belong to the "default"
    factory only; any other factory's stations live in the stations table (server/registers/store.py)."""
    from . import config

    return config.get_station(station_id) if current_factory_id(request) == DEFAULT_FACTORY else None
