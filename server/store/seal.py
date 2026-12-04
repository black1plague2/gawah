"""L3 owns hash-chain implementation. L0 freezes only the result shape."""
from ..domain.contracts import SealVerify


def verify() -> SealVerify:
    raise NotImplementedError("Seal verification belongs to L3")


def stamp(conn, table: str, values: dict) -> tuple[str | None, str | None]:
    """L3 assigns a chain link using this connection in the caller's insert transaction.

    table is rows or downtime; values contain the stored observation, including
    the server's photo digest for rows. Return (prev_hash, seal_hash).
    """
    return None, None
