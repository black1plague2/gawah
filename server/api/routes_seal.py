"""Seal verification HTTP adapter."""
from fastapi import APIRouter

from ..store import seal

router = APIRouter()


@router.get("/api/seal/verify", response_model=seal.ChainVerify)
def verify():
    return seal.verify()
