"""Seal verification HTTP adapter."""
from fastapi import APIRouter, Depends, Request

from ..auth import require_role
from ..store import seal
from ..tenancy import current_factory_id

router = APIRouter()


@router.get("/api/seal/verify", response_model=seal.ChainVerify)
def verify(request: Request, _: str = Depends(require_role("worker", "supervisor", "owner"))):
    """Check this factory's chain: rows, downtime, reviews and register entries."""
    return seal.verify(current_factory_id(request))
