"""Seal verification HTTP adapter."""
from fastapi import APIRouter, Request

from ..store import seal
from ..tenancy import current_factory_id

router = APIRouter()


@router.get("/api/seal/verify", response_model=seal.ChainVerify)
def verify(request: Request):
    """Check this factory's chain: rows, downtime, reviews and register entries."""
    return seal.verify(current_factory_id(request))
