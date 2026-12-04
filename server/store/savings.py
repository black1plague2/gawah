"""L3 owns savings calculations; no estimates are served by L0."""
from datetime import date

from ..domain.contracts import SavingsInputs, SavingsResponse


def calculate(inputs: SavingsInputs, from_date: date, to_date: date) -> SavingsResponse:
    raise NotImplementedError("Savings calculations belong to L3")
