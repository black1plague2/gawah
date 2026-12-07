"""Audit export (package 7): GET /api/rows.csv for a spreadsheet and GET /api/rows.json for the print view at /audit.
Both cover whole days in Asia/Kolkata, oldest row first. Wording: a production record, never "FSSAI-compliant"."""
import csv
import io
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

from .. import config, exports
from ..auth import require_role
from ..store import events, reviews
from ..tenancy import current_factory_id
from ..domain.contracts import ErrorBody, RowsRangeResponse
from .routes_rows import ReviewedRow

router = APIRouter()


class ReviewedRowsRangeResponse(RowsRangeResponse):
    rows: list[ReviewedRow]

CSV_COLUMNS = ["id", "created_at", "station_id", "station_name", "operator", "batch_no", "machine", "temperature_c",
               "rejects", "temp_out_of_limit", "rejects_over_limit", "transcript", "source", "audio_url",
               "photo_url", "photo_sha256", "witness_reading", "witness_status", "needs_review", "seal_hash", "prev_hash"]
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")  # a spreadsheet would run a cell starting with these as a formula


def _range(from_date: Optional[date], to_date: Optional[date]):
    """Neither given: today. Only from: from to today. Only to: that one day."""
    if events.out_of_bounds(from_date, to_date):
        return None
    last = to_date or events.today()
    first = from_date or last
    return None if last < first else (first, last)


def _bad_range():
    return JSONResponse(status_code=422, content={"error": "invalid_range", "message": "to is before from, or a date is outside 2000 to 2100"})


def csv_cell(column: str, value) -> str:
    if column == "created_at":
        return events.to_ist(value)
    if isinstance(value, bool):
        return "yes" if value else "no"
    if value is None:
        return ""
    text = str(value)
    return "'" + text if text.startswith(FORMULA_START) else text


@router.get("/api/rows.csv", responses={200: {"content": {"text/csv": {}}}, 422: {"model": ErrorBody}})
def rows_csv(request: Request, from_date: Optional[date] = Query(None, alias="from"), to_date: Optional[date] = Query(None, alias="to"),
             _: str = Depends(require_role("worker", "supervisor", "owner"))):
    span = _range(from_date, to_date)
    if span is None:
        return _bad_range()
    station = config.STATION["id"]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for row in events.rows_between(station, *span, current_factory_id(request)):
        writer.writerow([csv_cell(c, row[c]) for c in CSV_COLUMNS])
    name = f"gawah-{station}-{span[0].isoformat()}-to-{span[1].isoformat()}.csv"
    return Response(content="﻿" + out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _export_data(request, from_date, to_date, station, include_demo):
    """(data, None) or (None, error response) for the Excel and printable-register routes. Everything is read for
    the signed-in factory only."""
    span = _range(from_date, to_date)
    if span is None:
        return None, _bad_range()
    factory_id = current_factory_id(request)
    try:
        station_id = exports.resolve_station(station, factory_id)
    except exports.UnknownStation:
        return None, JSONResponse(status_code=422, content={"error": "unknown_station", "message": "Unknown station"})
    return exports.collect(*span, station_id, include_seed=include_demo, factory_id=factory_id), None


@router.get("/api/rows.xlsx", responses={200: {"content": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {}}},
                                          422: {"model": ErrorBody}})
def rows_xlsx(request: Request, from_date: Optional[date] = Query(None, alias="from"), to_date: Optional[date] = Query(None, alias="to"),
              station: Optional[str] = Query(None, description="a station id, or all; default is the first station"),
              include_demo: bool = Query(False), _: str = Depends(require_role("supervisor", "owner"))):
    """Excel workbook: Records (with each row's seal hash and review), Downtime, Entries (register entries, one column per field), About. Dates are whole IST days."""
    data, error = _export_data(request, from_date, to_date, station, include_demo)
    if error:
        return error
    return Response(content=exports.build_xlsx(data), headers={"Content-Disposition": f'attachment; filename="{exports.xlsx_name(data)}"'},
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/api/register.html", response_class=HTMLResponse, responses={422: {"model": ErrorBody}})
def register_html(request: Request, from_date: Optional[date] = Query(None, alias="from"), to_date: Optional[date] = Query(None, alias="to"),
                  station: Optional[str] = Query(None), include_demo: bool = Query(False),
                  _: str = Depends(require_role("supervisor", "owner"))):
    """A printable register (landscape A4, print-CSS). Use the browser's Print, Save as PDF."""
    data, error = _export_data(request, from_date, to_date, station, include_demo)
    if error:
        return error
    return HTMLResponse(exports.build_register_html(data))


@router.get("/api/rows.json", response_model=ReviewedRowsRangeResponse, responses={422: {"model": ErrorBody}})
def rows_json(request: Request, from_date: Optional[date] = Query(None, alias="from"), to_date: Optional[date] = Query(None, alias="to"),
              _: str = Depends(require_role("worker", "supervisor", "owner"))):
    span = _range(from_date, to_date)
    if span is None:
        return _bad_range()
    return {"from_date": span[0].isoformat(), "to_date": span[1].isoformat(),
            "rows": reviews.attach(events.rows_between(config.STATION["id"], *span, current_factory_id(request)))}
