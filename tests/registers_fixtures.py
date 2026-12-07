"""Shared sample templates and a tiny app that lets a test choose the factory with a header."""
import copy

from fastapi import FastAPI

MAINTENANCE = {
    "id": "maintenance", "name_en": "Maintenance", "name_hi": "मरम्मत",
    "fields": [
        {"key": "machine", "label_en": "Machine", "label_hi": "मशीन", "type": "choice",
         "choices_from": "station_machines", "spoken_aliases": ["machine", "मशीन"]},
        {"key": "problem", "label_en": "Problem", "label_hi": "खराबी", "type": "text", "required": False,
         "spoken_aliases": ["problem", "खराबी"]},
        {"key": "repaired", "label_en": "Repair done", "label_hi": "मरम्मत", "type": "yes_no",
         "spoken_aliases": ["repair", "repaired", "मरम्मत"]},
        {"key": "downtime_min", "label_en": "Downtime", "label_hi": "बंद रहा", "type": "number", "integer": True,
         "unit": "min", "unit_hi": "मिनट", "min": 0, "max": 1440, "spoken_aliases": ["downtime", "बंद"],
         "spoken_units": ["minute", "minutes", "मिनट"]},
        {"key": "severity", "label_en": "Severity", "label_hi": "गंभीरता", "type": "choice", "required": False,
         "choices": [{"value": "low", "label_hi": "कम", "spoken_aliases": ["low", "kam"]},
                     {"value": "high", "label_hi": "ज़्यादा", "spoken_aliases": ["high", "zyada"]}]},
    ],
    "rules": [
        {"id": "long_stop", "field": "downtime_min", "op": "above", "max": 60, "action": "needs_review"},
        {"id": "not_repaired", "field": "repaired", "op": "is", "value": False, "action": "flag"},
    ],
}

# A pressure register with a dial photo check on a non-temperature field.
PRESSURE = {
    "id": "pressure", "name_en": "Pressure log", "name_hi": "प्रेशर",
    "fields": [
        {"key": "pressure", "label_en": "Pressure", "label_hi": "प्रेशर", "type": "number", "integer": True,
         "unit": "bar", "unit_hi": "बार", "min": 0, "max": 20, "witness": "dial", "tolerance": 1,
         "spoken_aliases": ["pressure", "प्रेशर"], "spoken_units": ["bar", "बार"]},
        {"key": "approved", "label_en": "Approved", "label_hi": "मंज़ूर", "type": "yes_no",
         "spoken_aliases": ["approved", "मंज़ूर"]},
    ],
    "rules": [{"id": "high_pressure", "field": "pressure", "op": "outside", "min": 4, "max": 12, "action": "needs_review"}],
}

STATION = {"id": "line-3", "name": "Line 3", "name_hi": "लाइन 3",
           "machines": [{"name": "Press 1", "name_hi": "प्रेस 1"}, {"name": "Press 2", "name_hi": "प्रेस 2"}],
           "register_ids": ["production", "maintenance", "pressure"]}


def template(**changes):
    data = copy.deepcopy(MAINTENANCE)
    data.update(changes)
    return data


def make_app():
    """The register routes plus the legacy ones, with the factory taken from the X-Test-Factory header the way the
    accounts middleware will set request.state.factory_id."""
    from server.api import (routes_downtime, routes_events, routes_export, routes_registers, routes_rows,
                            routes_savings, routes_seal)

    app = FastAPI()

    @app.middleware("http")
    async def pick_factory(request, call_next):
        request.state.factory_id = request.headers.get("x-test-factory")
        return await call_next(request)

    for module in (routes_registers, routes_rows, routes_seal, routes_events, routes_downtime, routes_export,
                   routes_savings):
        app.include_router(module.router)
    return app


def setup_factory(client, factory, register_templates=(MAINTENANCE, PRESSURE), station=STATION):
    """Publish templates and the station for one factory; return nothing, assert everything worked."""
    headers = {"x-test-factory": factory}
    for t in register_templates:
        assert client.post("/api/registers", json=t, headers=headers).status_code == 201
    assert client.post("/api/stations", json=station, headers=headers).status_code == 201
