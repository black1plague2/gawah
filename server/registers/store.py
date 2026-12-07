"""Registers, stations and entries on top of server/store/db.py (SQLite or Postgres, same code).

Every function takes the factory id first and filters by it: one factory can never read or write another's rows.
"""
import json
from datetime import date

from .. import config
from ..accuracy import log as accuracy_log
from ..store import db, events, seal
from . import builtin, idempotency, schema
from .template import RegisterTemplate

DEFAULT_FACTORY = "default"


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


# ---- registers (templates), versioned ----

def _template(row: dict) -> RegisterTemplate:
    return RegisterTemplate.model_validate({**json.loads(row["template_json"]), "version": row["version"]})


def get_register(factory_id: str, register_id: str, version: int | None = None) -> RegisterTemplate | None:
    """A stored register (the latest version, or the one asked for), or a built-in. None when unknown."""
    stored = db.query("SELECT * FROM registers WHERE factory_id = ? AND id = ? "
                      + ("AND version = ? " if version else "") + "ORDER BY version DESC LIMIT 1",
                      (factory_id, register_id, *([version] if version else [])))
    if stored:
        return _template(stored[0])
    built = builtin.BUILTIN.get(register_id)
    return built if built and version in (None, built.version) else None


def list_registers(factory_id: str) -> list[RegisterTemplate]:
    """The built-ins, then this factory's own, newest version of each."""
    latest = {}
    for row in db.query("SELECT * FROM registers WHERE factory_id = ? ORDER BY id, version", (factory_id,)):
        latest[row["id"]] = row
    return [*builtin.BUILTIN.values(), *(_template(r) for r in latest.values())]


def visible_registers(factory_id: str) -> list[RegisterTemplate]:
    """What pickers and listings show. A real (non-demo) factory does not see the built-in `production` register: its
    templates include their own production log, and two "Production log" entries confuse owners. The register still
    works for anything that already uses it. The demo factory, and any factory not in the accounts table, see it."""
    from ..store import accounts  # late import: accounts does not depend on registers
    listed = list_registers(factory_id)
    factory = accounts.get_factory(factory_id)
    if factory is None or factory["demo"]:
        return listed
    return [t for t in listed if t.id != builtin.PRODUCTION_ID]


class RegisterError(ValueError):
    pass


class RegisterConflict(RegisterError):
    pass


MAX_REGISTER_VERSIONS = 500  # per factory; a pilot factory has a handful
MAX_STATIONS = 500


def save_register(
    factory_id: str, template: RegisterTemplate, *, expected_version: int | None = None
) -> RegisterTemplate:
    """Store a new version of a template (version 1 if it is new). Built-in ids are reserved."""
    if template.id in builtin.BUILTIN:
        raise RegisterError(f"{template.id} is a built-in register; copy it under a new id")

    def work(tx):
        if tx.execute("SELECT COUNT(*) AS n FROM registers WHERE factory_id = ?", (factory_id,))[0]["n"] >= MAX_REGISTER_VERSIONS:
            raise RegisterError("too many register versions")
        last = tx.execute("SELECT MAX(version) AS v FROM registers WHERE factory_id = ? AND id = ?",
                          (factory_id, template.id))[0]["v"] or 0
        if expected_version is not None and last != expected_version:
            raise RegisterConflict("the register changed, try again")
        saved = template.model_copy(update={"version": last + 1})
        tx.execute("INSERT INTO registers (factory_id, id, version, name_en, name_hi, template_json, created_at) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (factory_id, saved.id, saved.version, saved.name_en, saved.name_hi,
                    canonical(saved.model_dump(mode="json", exclude={"version"})), db.iso(db.now())))
        return saved

    return db.transaction(work)


# ---- stations ----

def _legacy_station(raw: dict) -> dict:
    """A station from server/domain/stations.json, in the shape stations have in the table."""
    return {"id": raw["id"], "name": raw["name"], "name_hi": "", "register_ids": [builtin.PRODUCTION_ID],
            "machines": [{"name": m["name"], "name_hi": m.get("name_hi", "")} for m in raw["machines"]],
            "limits": raw["limits"], "dial_hint": raw.get("dial_hint", ""), "legacy": True}


def get_station(factory_id: str, station_id: str) -> dict | None:
    rows = db.query("SELECT * FROM stations WHERE factory_id = ? AND id = ?", (factory_id, station_id))
    if rows:
        r = rows[0]
        # A station with no machines listed is its own single machine, so a required Machine field can still be filled.
        machines = json.loads(r["machines_json"]) or [{"name": r["name"], "name_hi": r["name_hi"]}]
        return {"id": r["id"], "name": r["name"], "name_hi": r["name_hi"], "machines": machines,
                "register_ids": json.loads(r["register_ids_json"]), "legacy": False}
    if factory_id == DEFAULT_FACTORY and station_id in config.STATIONS:
        return _legacy_station(config.STATIONS[station_id])
    return None


def list_stations(factory_id: str) -> list[dict]:
    stored = [get_station(factory_id, r["id"]) for r in
              db.query("SELECT id FROM stations WHERE factory_id = ? ORDER BY id", (factory_id,))]
    legacy = [_legacy_station(s) for s in config.STATIONS.values()] if factory_id == DEFAULT_FACTORY else []
    return legacy + stored


def create_station(factory_id: str, station: dict) -> dict:
    """Add a station. Raises RegisterError when the id is taken or a register id is unknown."""
    if get_station(factory_id, station["id"]):
        raise RegisterError(f"station {station['id']} already exists")
    if db.query("SELECT COUNT(*) AS n FROM stations WHERE factory_id = ?", (factory_id,))[0]["n"] >= MAX_STATIONS:
        raise RegisterError("too many stations")
    for register_id in station["register_ids"]:
        if get_register(factory_id, register_id) is None:
            raise RegisterError(f"unknown register: {register_id}")
    db.query("INSERT INTO stations (factory_id, id, name, name_hi, machines_json, register_ids_json, created_at) "
             "VALUES (?, ?, ?, ?, ?, ?, ?)",
             (factory_id, station["id"], station["name"], station.get("name_hi", ""),
              canonical(station.get("machines", [])), canonical(station["register_ids"]), db.iso(db.now())))
    return get_station(factory_id, station["id"])


def template_for_station(factory_id: str, station: dict, register_id: str, version: int | None = None):
    """The template a station uses, with the station's own limits when it has them. None when the station does not
    keep that register or it does not exist."""
    if register_id not in station["register_ids"]:
        return None
    found = get_register(factory_id, register_id, version)
    return builtin.for_station(found, station) if found else None


# ---- entries ----

def entry_dict(row: dict) -> dict:
    return {"id": row["id"], "register_id": row["register_id"], "register_version": row["register_version"],
            "station_id": row["station_id"], "worker_id": row["worker_id"], "values": json.loads(row["values_json"]),
            "status": row["status"], "flags": json.loads(row["flags_json"]), "witness": json.loads(row["witness_json"]),
            "source": row["source"], "transcript": row["transcript"], "client_created_at": row["client_created_at"],
            "created_at": row["created_at"], "seal_hash": row["seal_hash"], "prev_hash": row["prev_hash"]}


def insert_entry(factory_id: str, entry: dict, idempotency_key: str | None, render, *,
                 correction: dict | None = None) -> dict:
    """Seal and store one validated entry. With a key, an earlier save under it is returned (idempotency.Replay)
    instead of saving again. `render(entry_dict)` is the JSON a repeat will get."""
    values = {"factory_id": factory_id, "register_id": entry["register_id"],
              "register_version": entry["register_version"], "station_id": entry["station_id"],
              "worker_id": entry["worker_id"], "values_json": canonical(entry["values"]),
              "flags_json": canonical(entry["flags"]), "witness_json": canonical(entry["witness"]),
              "status": entry["status"], "source": entry["source"], "transcript": entry["transcript"],
              "idempotency_key": idempotency_key, "client_created_at": entry.get("client_created_at"),
              "created_at": db.iso(db.now())}

    def work(tx):
        if idempotency_key:
            idempotency.check(tx.conn, factory_id, "entries", idempotency_key)
        values["prev_hash"], values["seal_hash"] = seal.stamp(tx.conn, "entries", values)
        columns = schema.ENTRY_COLUMNS
        saved = tx.execute(f"INSERT INTO entries ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))}) "
                           "RETURNING *", [values[c] for c in columns])[0]
        result = entry_dict(saved)
        if correction is not None:
            accuracy_log.insert_correction_tx(tx, {**correction, "entry_id": saved["id"]})
        if idempotency_key:
            idempotency.remember(tx.conn, factory_id, "entries", idempotency_key, 201, render(result),
                                 values["created_at"])
        return result

    return db.transaction(work)


def list_entries(factory_id: str, *, register_id: str | None = None, station_id: str | None = None,
                 first: date | None = None, last: date | None = None, after_id: int = 0, limit: int = 200) -> list[dict]:
    """Entries newest first. `first` and `last` are whole days in Asia/Kolkata, both included."""
    where, params = ["factory_id = ?", "id > ?"], [factory_id, after_id]
    if register_id:
        where.append("register_id = ?")
        params.append(register_id)
    if station_id:
        where.append("station_id = ?")
        params.append(station_id)
    if first or last:
        start, end = events.day_bounds(first or last, last or first)
        where += ["created_at >= ?", "created_at < ?"]
        params += [start, end]
    rows = db.query(f"SELECT * FROM entries WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?", (*params, limit))
    return [entry_dict(r) for r in rows]
