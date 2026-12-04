from datetime import date

import pytest

from server import config
from server.domain.contracts import SavingsInputs
from server.store import savings


def test_zero_inputs_and_negative_logging_time_are_not_claimed_as_savings():
    zero = savings.calculate(SavingsInputs(), date(2026, 12, 4), date(2026, 12, 4))
    assert zero.total_inr == zero.low_inr == zero.high_inr == 0
    assert [line.value_inr for line in zero.lines] == [0, 0, 0, 0]
    slower = savings.calculate(SavingsInputs(operators=1, shifts=1, days=1, paper_minutes=1,
                                            gawah_minutes=2, labour_rate_inr=60),
                               date(2026, 12, 4), date(2026, 12, 4))
    assert slower.total_inr == -1


def test_savings_route_uses_defaults_and_editable_inputs(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from server.api import routes_savings

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    app = FastAPI()
    app.include_router(routes_savings.router)
    client = TestClient(app)
    response = client.get("/api/savings?station_id=moulding-line&from=2026-12-04&to=2026-12-04")
    assert response.status_code == 200
    assert response.json()["total_inr"] == 88053.33
    overridden = client.get("/api/savings?station_id=moulding-line&share_avoided=0&downtime_hours=0")
    assert overridden.status_code == 200
    assert overridden.json()["total_inr"] == 16293.33


def test_calculate_rejects_nonfinite_results():
    with pytest.raises(ValueError, match="finite"):
        savings.calculate(SavingsInputs(output_value_inr=float("inf")),
                          date(2026, 12, 4), date(2026, 12, 4))


def test_measured_downtime_is_projected_and_override_wins(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from server.api import routes_savings
    from server.domain.contracts import DowntimeIn
    from server.store import db

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "now", lambda: datetime(2026, 12, 4, 0, 0, tzinfo=timezone.utc))
    db.add_downtime(DowntimeIn(station_id="moulding-line", machine="Machine 1", minutes=60,
                               reason_code="breakdown", source="typed"))
    db.add_row(config.get_station("moulding-line"), dict(batch_no=1, machine="Machine 1",
               temperature_c=220, rejects=5, transcript="", source="typed", audio_url=None))
    app = FastAPI()
    app.include_router(routes_savings.router)
    client = TestClient(app)
    response = client.get("/api/savings?station_id=moulding-line&from=2026-12-04&to=2026-12-05")
    body = response.json()
    assert response.status_code == 200
    assert body["lines"][1]["inputs"]["downtime_hours"] == 13
    assert body["lines"][1]["value_inr"] == 780
    assert response.headers["X-Gawah-Downtime-Input"] == "observed_daily_average_projected_to_working_days"
    assert response.headers["X-Gawah-Rejects-Observed"] == "5"
    assert "no_event_duration" in response.headers["X-Gawah-Logging-Input"]
    overridden = client.get("/api/savings?station_id=moulding-line&downtime_hours=0")
    assert overridden.json()["lines"][1]["value_inr"] == 0
    assert overridden.headers["X-Gawah-Downtime-Input"] == "query_override"


@pytest.mark.parametrize("query,status", [
    ("station_id=missing", 404), ("from=2026-12-05&to=2026-12-04", 422),
    ("share_avoided=1.1", 422), ("days=-1", 422), ("gawah_minutes=nan", 422),
    ("output_value_inr=inf", 422), ("operators=2.5", 422),
])
def test_invalid_savings_queries(query, status, tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from server.api import routes_savings

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    app = FastAPI()
    app.include_router(routes_savings.router)
    assert TestClient(app).get("/api/savings?" + query).status_code == status


@pytest.mark.parametrize("station_id,expected,low,high,lines", [
    ("oven-line", 27560, 13780, 55120, [14040, 0, 8320, 5200]),
    ("moulding-line", 88053.33, 44026.67, 176106.67, [46800, 24960, 11093.33, 5200]),
])
def test_worked_monthly_examples(station_id, expected, low, high, lines):
    inputs = SavingsInputs(**config.get_station(station_id)["savings_defaults"])
    result = savings.calculate(inputs, date(2026, 12, 4), date(2026, 12, 4))
    assert result.total_inr == pytest.approx(expected, abs=0.01)
    assert [line.key for line in result.lines] == ["A", "B", "C", "D"]
    assert [line.value_inr for line in result.lines] == pytest.approx(lines, abs=0.01)
    assert result.low_inr == pytest.approx(low, abs=0.01)
    assert result.high_inr == pytest.approx(high, abs=0.01)
    assert all(line.inputs == inputs for line in result.lines)
