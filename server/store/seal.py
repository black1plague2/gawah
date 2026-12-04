"""L3 owns hash-chain implementation. L0 freezes only the result shape."""
from ..domain.contracts import SealVerify


def verify() -> SealVerify:
    raise NotImplementedError("Seal verification belongs to L3")
