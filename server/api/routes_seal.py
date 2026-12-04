"""Seal verification HTTP adapter."""
from fastapi import APIRouter

from ..domain.contracts import SealVerify
from ..store import seal

router = APIRouter()


@router.get("/api/seal/verify", response_model=SealVerify)
def verify():
    return seal.verify()
