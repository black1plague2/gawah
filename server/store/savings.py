"""Monthly A–D estimates with explicit, editable inputs; never guaranteed returns."""
from datetime import date
from math import isfinite

from ..domain.contracts import SavingsInputs, SavingsLine, SavingsResponse
from ..tenancy import DEFAULT_FACTORY
from . import db, events


def calculate(inputs: SavingsInputs, from_date: date, to_date: date) -> SavingsResponse:
    """Apply market.md section 4. Dates identify the observation window, not the month length."""
    if to_date < from_date:
        raise ValueError("to is before from")
    i = inputs
    if not all(isfinite(value) for value in i.model_dump().values()):
        raise ValueError("Inputs must be finite")
    amounts = [
        ("A", "Scrap avoided", i.output_value_inr * i.baseline_loss_pct * i.share_avoided * i.cost_factor),
        ("B", "Downtime recovered", i.downtime_hours * i.share_recovered * i.contribution_per_hour_inr),
        ("C", "Logging time", i.operators * i.shifts * i.days * (i.paper_minutes - i.gawah_minutes)
         / 60 * i.labour_rate_inr),
        ("D", "Supervisor compiling", i.supervisor_hours_per_day * i.days * i.supervisor_rate_inr),
    ]
    if not all(isfinite(value) for _, _, value in amounts):
        raise ValueError("Savings must be finite")
    lines = [SavingsLine(key=key, label=label, value_inr=round(value, 2), inputs=i)
             for key, label, value in amounts]
    total = sum(value for _, _, value in amounts)
    if not isfinite(total * 2):
        raise ValueError("Savings bounds must be finite")
    return SavingsResponse(from_date=from_date, to_date=to_date, lines=lines,
                           total_inr=round(total, 2), low_inr=round(total * 0.5, 2),
                           high_inr=round(total * 2, 2))


def estimate(station: dict, first: date, last: date, overrides: dict,
             factory_id: str = DEFAULT_FACTORY) -> tuple[SavingsResponse, dict]:
    """Project observed daily downtime to working days, preserving explicit client overrides.

    Reject counts cannot establish a loss fraction without output quantity and value.
    Events have no duration column; gawah_minutes remains an editable assumption.
    Provenance accompanies the frozen response through HTTP headers.
    """
    inputs = SavingsInputs(**{**station["savings_defaults"], **overrides})
    if not all(isfinite(value) for value in inputs.model_dump().values()):
        raise ValueError("Inputs must be finite")
    start, end = events.day_bounds(first, last)
    observations = db.query("SELECT minutes FROM downtime WHERE factory_id = ? AND station_id = ? "
                            "AND created_at >= ? AND created_at < ?", (factory_id, station["id"], start, end))
    source = "query_override" if "downtime_hours" in overrides else "station_assumption"
    if observations and "downtime_hours" not in overrides:
        hours = sum(record["minutes"] for record in observations) / 60
        inputs = inputs.model_copy(update={"downtime_hours": hours / ((last - first).days + 1) * inputs.days})
        source = "observed_daily_average_projected_to_working_days"
    rejects = sum(record["rejects"] for record in events.rows_between(station["id"], first, last, factory_id)
                  if record["source"] != "seed")
    return calculate(inputs, first, last), {
        "X-Gawah-Downtime-Input": source,
        "X-Gawah-Rejects-Observed": rejects,
        "X-Gawah-Loss-Input": "query_override" if "baseline_loss_pct" in overrides else "station_assumption_no_output_denominator",
        "X-Gawah-Logging-Input": "query_override" if "gawah_minutes" in overrides else "station_assumption_no_event_duration",
    }
