"""Check an entry's values against a template, and run the template's rules. Pure: no database, no network."""
import math
import re

from .template import Choice, FieldDef, RegisterTemplate, Rule

PHOTO_URL = re.compile(r"^/photos/[a-z0-9]{1,64}\.(jpg|jpeg|png|webp)$")
MAX_TEXT = 500
MAX_QR = 200


def choice_options(field: FieldDef, station: dict | None) -> list[Choice]:
    """The choices a worker may pick: the field's own, or the station's machines."""
    if field.choices_from == "station_machines":
        options = []
        machines = (station or {}).get("machines") or []
        if not machines and station and station.get("name"):  # no machines listed: the station is its own machine
            machines = [{"name": station["name"], "name_hi": station.get("name_hi", "")}]
        for machine in machines:
            name = machine["name"]
            hindi = machine.get("name_hi", "")
            options.append(Choice(value=name, label_en=name, label_hi=hindi,
                                  spoken_aliases=[w for w in dict.fromkeys([name, hindi]) if w]))
        return options
    return field.choices


def _error(key: str, reason: str, message: str) -> dict:
    return {"field": key, "reason": reason, "message": message}


def check_value(field: FieldDef, value, station: dict | None):
    """Return (clean value, None) or (None, error). `value` is not None."""
    t = field.type
    if t == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            return None, _error(field.key, "not_a_number", f"{field.key} must be a number")
        if field.integer:
            if value != int(value):
                return None, _error(field.key, "not_whole", f"{field.key} must be a whole number")
            value = int(value)
        if (field.min is not None and value < field.min) or (field.max is not None and value > field.max):
            low = "" if field.min is None else f"{field.min:g}"
            high = "" if field.max is None else f"{field.max:g}"
            return None, _error(field.key, "out_of_range", f"{field.key} {value:g} is outside {low} to {high}")
        return value, None
    if t == "choice":
        allowed = {c.value for c in choice_options(field, station)}
        if value not in allowed:
            return None, _error(field.key, "unknown_choice", f"{field.key}: {value!r} is not one of {sorted(allowed)}")
        return value, None
    if t == "yes_no":
        if not isinstance(value, bool):
            return None, _error(field.key, "not_yes_no", f"{field.key} must be true or false")
        return value, None
    if not isinstance(value, str):
        return None, _error(field.key, "not_text", f"{field.key} must be text")
    value = value.strip()
    if t == "photo":
        if not PHOTO_URL.fullmatch(value):
            return None, _error(field.key, "bad_photo", f"{field.key} must be an uploaded photo")
        return value, None
    limit = MAX_QR if t == "qr" else MAX_TEXT
    if len(value) > limit:
        return None, _error(field.key, "too_long", f"{field.key} is longer than {limit} characters")
    return (value, None) if value else (None, None)


def validate_values(template: RegisterTemplate, station: dict | None, values: dict):
    """Return (clean values, errors). Unknown keys, wrong types, out-of-range numbers and missing required fields
    are errors. Optional fields left empty are simply absent from the clean values."""
    errors, clean = [], {}
    known = {f.key for f in template.fields}
    for key in values:
        if key not in known:
            errors.append(_error(str(key), "unknown_field", f"{key} is not a field of this register"))
    for field in template.fields:
        raw = values.get(field.key)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            if field.required:
                errors.append(_error(field.key, "required", f"{field.key} is required"))
            continue
        value, error = check_value(field, raw, station)
        if error:
            errors.append(error)
        elif value is not None:
            clean[field.key] = value
        elif field.required:
            errors.append(_error(field.key, "required", f"{field.key} is required"))
    return clean, errors


def _fires(rule: Rule, value) -> bool:
    if rule.op == "outside":
        return (rule.min is not None and value < rule.min) or (rule.max is not None and value > rule.max)
    if rule.op == "above":
        return value > rule.max
    if rule.op == "below":
        return value < rule.min
    return (value == rule.value) if rule.op == "is" else (value != rule.value)


def fired_rules(template: RegisterTemplate, values: dict) -> list[Rule]:
    """The rules this entry breaks, in template order. A rule about a missing value cannot fire."""
    return [r for r in template.rules if values.get(r.field) is not None and _fires(r, values[r.field])]


def entry_status(fired: list[Rule], witness_statuses=()) -> str:
    """needs_review when a review rule fired or a dial photo disagrees with, or cannot confirm, the number."""
    if any(r.action == "needs_review" for r in fired) or any(s in ("mismatch", "unreadable") for s in witness_statuses):
        return "needs_review"
    return "saved"
