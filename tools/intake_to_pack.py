"""Turn a filled intake workbook into a factory pack (JSON).

    python tools/intake_to_pack.py intake.xlsx -o pack.json

Reads the sheets made by tools/intake/make_intake_template.py. Ignores blank rows and rows marked EXAMPLE.
Checks everything it can offline and prints errors as "Sheet 'Stations', row 7: ..." (exit 1, no file written).

Standard library + openpyxl only. It does NOT import the server package: the six templates are read as plain
JSON from server/studio/templates/ so the checks run with no env, database or keys. PINs and passwords are
never read or written.
"""
import argparse
import json
import re
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = ROOT / "server" / "studio" / "templates"
SLUG = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
FIELD_TYPES = {"number", "text", "choice", "yes_no", "photo", "qr"}
NUMERIC_OPS = {"outside", "above", "below"}
OPS = NUMERIC_OPS | {"is", "is_not"}
ROLES = {"worker", "supervisor"}
OVERRIDE_KEYS = {"label_en", "label_hi", "min", "max", "add_spoken_aliases"}  # the only keys the importer allows
SHEETS = ["Factory", "Stations", "Registers", "Fields", "Limits", "People", "Words"]
MAX = {"registers": 50, "stations": 500, "people": 500, "vocabulary": 2000}


class Errors:
    def __init__(self):
        self.items: list[str] = []
        self.warnings: list[str] = []

    def add(self, sheet, row, message):
        where = f"Sheet '{sheet}'" + (f", row {row}" if row else "")
        self.items.append(f"{where}: {message}")

    def warn(self, sheet, row, message):
        self.warnings.append(f"Sheet '{sheet}', row {row}: {message}")


def load_templates() -> dict:
    out = {}
    for f in sorted(TEMPLATE_DIR.glob("*.json")):
        t = json.loads(f.read_text(encoding="utf-8"))
        out[t["id"]] = t
    return out


def clean(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def rows(wb, sheet, errs):
    """Yield (excel_row, {header: cleaned value}) for real data rows (not blank, not EXAMPLE)."""
    if sheet not in wb.sheetnames:
        errs.add(sheet, None, "this sheet is missing. Start again from intake-template.xlsx")
        return
    ws = wb[sheet]
    headers = [clean(c.value) for c in ws[2]]
    for r in range(3, ws.max_row + 1):
        values = [ws.cell(r, i + 1).value for i in range(len(headers))]
        cells = [clean(v) for v in values]
        if not any(cells):
            continue
        if any(c.upper().startswith("EXAMPLE") for c in cells):
            continue
        yield r, {h: c for h, c in zip(headers, cells) if h}, {h: v for h, v in zip(headers, values) if h}


def num(sheet, row, label, text, errs):
    if text == "":
        return None
    try:
        v = float(text)
    except ValueError:
        errs.add(sheet, row, f"{label} must be a number, got '{text}'")
        return None
    return int(v) if v.is_integer() else v


def split(text):
    return [p.strip() for p in text.replace("\n", ",").split(",") if p.strip()]


def yes_no(sheet, row, label, text, errs, default):
    if text == "":
        return default
    if text.lower() in ("yes", "y", "true", "haan", "हाँ"):
        return True
    if text.lower() in ("no", "n", "false", "nahi", "नहीं"):
        return False
    errs.add(sheet, row, f"{label} must be yes or no, got '{text}'")
    return default


def slugify(text):
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return s if s and s[0].isalpha() else ("f_" + s if s else "")


def convert(path, errs: Errors) -> dict | None:
    wb = load_workbook(path, data_only=True)
    templates = load_templates()
    pack = {"pack_version": 1}

    # Factory
    factories = list(rows(wb, "Factory", errs))
    if not factories:
        if "Factory" in wb.sheetnames:
            errs.add("Factory", 3, "fill one row: the factory name (delete the EXAMPLE row)")
    else:
        if len(factories) > 1:
            errs.add("Factory", factories[1][0], "only one factory row is allowed")
        r, v, _ = factories[0]
        if not v.get("Factory name"):
            errs.add("Factory", r, "Factory name is empty")
        shifts = split(v.get("Shifts (comma list)", ""))
        if len(set(shifts)) != len(shifts):
            errs.add("Factory", r, "shifts must be different from each other")
        pack["factory"] = {"name": v.get("Factory name", ""), "name_hi": v.get("Hindi name", ""), "shifts": shifts}
        consent = yes_no("Factory", r, "Audio consent", v.get("Audio consent (yes/no)", ""), errs, False)
        days = num("Factory", r, "Keep data days", v.get("Keep data days", ""), errs)
        if days is not None and (days != int(days) or days < 1):
            errs.add("Factory", r, "Keep data days must be a whole number of 1 or more")
        pack["settings"] = {"audio_consent": consent, "retention_days": int(days) if days else 30}

    # Registers
    registers: dict[str, dict] = {}
    for r, v, _ in rows(wb, "Registers", errs):
        rid, tid = v.get("Register id", ""), v.get("Template", "")
        if not SLUG.match(rid):
            errs.add("Registers", r, f"Register id '{rid}' is not valid: use small letters, digits, _ or - and start with a letter")
            continue
        if rid in registers:
            errs.add("Registers", r, f"Register id '{rid}' is used twice")
            continue
        if tid not in templates:
            errs.add("Registers", r, f"unknown template '{tid}'. Choose one of: {', '.join(templates)}")
            continue
        name = v.get("Name") or templates[tid]["name_en"]
        reg = {"from_template": tid, "id": rid, "name_en": name, "name_hi": v.get("Hindi name", "") or templates[tid].get("name_hi", ""),
               "field_overrides": {}, "remove_fields": [], "add_fields": [], "rule_overrides": {},
               "remove_rules": [], "add_rules": []}
        registers[rid] = reg
    if len(registers) > MAX["registers"]:
        errs.add("Registers", None, f"too many registers (max {MAX['registers']})")

    def field_info(rid):
        """key -> type for a register's template fields plus fields added so far."""
        reg = registers[rid]
        info = {f["key"]: f["type"] for f in templates[reg["from_template"]]["fields"]}
        info.update({f["key"]: f["type"] for f in reg["add_fields"]})
        return info

    # Fields
    for r, v, raw in rows(wb, "Fields", errs):
        rid = v.get("Register id", "")
        if rid not in registers:
            errs.add("Fields", r, f"register '{rid}' is not defined on the Registers sheet")
            continue
        reg = registers[rid]
        tpl_fields = {f["key"]: f for f in templates[reg["from_template"]]["fields"]}
        key = v.get("Field key or new", "")
        ftype = v.get("Type", "")
        if ftype and ftype not in FIELD_TYPES:
            errs.add("Fields", r, f"unknown field type '{ftype}'. Choose one of: {', '.join(sorted(FIELD_TYPES))}")
            continue
        lo = num("Fields", r, "Min", v.get("Min", ""), errs)
        hi = num("Fields", r, "Max", v.get("Max", ""), errs)
        if lo is not None and hi is not None and lo > hi:
            errs.add("Fields", r, f"Min ({lo}) is above Max ({hi})")
            continue
        aliases = split(v.get("Extra spoken words", ""))
        if key.lower() == "new":
            label = v.get("Label EN", "")
            new_key = v.get("New field key", "") or slugify(label)
            if not label:
                errs.add("Fields", r, "a new field needs a Label EN")
                continue
            if not SLUG.match(new_key):
                errs.add("Fields", r, f"field key '{new_key}' is not valid: small letters, digits, _ or -, starting with a letter")
                continue
            if new_key in field_info(rid):
                errs.add("Fields", r, f"field '{new_key}' already exists in register '{rid}'")
                continue
            if not ftype:
                errs.add("Fields", r, "a new field needs a Type")
                continue
            choices = split(v.get("Choices (choice type)", ""))
            if ftype == "choice" and not choices:
                errs.add("Fields", r, "a choice field needs Choices (comma list)")
                continue
            if ftype != "choice" and choices:
                errs.add("Fields", r, "only a choice field has Choices")
                continue
            if ftype != "number" and (lo is not None or hi is not None):
                errs.add("Fields", r, "Min and Max are only for number fields")
                continue
            if len(set(choices)) != len(choices):
                errs.add("Fields", r, "choices must be different from each other")
                continue
            fd = {"key": new_key, "label_en": label, "label_hi": v.get("Label HI", ""), "type": ftype,
                  "required": yes_no("Fields", r, "Required", v.get("Required (yes/no)", ""), errs, True)}
            if v.get("Unit"):
                fd["unit"] = v["Unit"]
            if aliases:
                fd["spoken_aliases"] = aliases
            if choices:
                fd["choices"] = [{"value": c} for c in choices]
            if lo is not None:
                fd["min"] = lo
            if hi is not None:
                fd["max"] = hi
            reg["add_fields"].append(fd)
        else:
            if key not in tpl_fields:
                added = {f["key"] for f in reg["add_fields"]}
                hint = ", ".join(tpl_fields)
                errs.add("Fields", r, f"'{key}' is not a field of template '{reg['from_template']}'"
                         + (" (it was added on an earlier row)" if key in added else f". Its fields: {hint}. Write new to add a field"))
                continue
            tf = tpl_fields[key]
            if ftype and ftype != tf["type"]:
                errs.add("Fields", r, f"cannot change the type of '{key}' (it is {tf['type']}). Remove it and add a new field instead")
                continue
            if (lo is not None or hi is not None) and tf["type"] != "number":
                errs.add("Fields", r, f"Min and Max are only for number fields; '{key}' is {tf['type']}")
                continue
            ov = {}
            if v.get("Label EN"):
                ov["label_en"] = v["Label EN"]
            if v.get("Label HI"):
                ov["label_hi"] = v["Label HI"]
            if lo is not None:
                ov["min"] = lo
            if hi is not None:
                ov["max"] = hi
            if aliases:
                ov["add_spoken_aliases"] = aliases
            eff_lo = ov.get("min", tf.get("min"))
            eff_hi = ov.get("max", tf.get("max"))
            if eff_lo is not None and eff_hi is not None and eff_lo > eff_hi:
                errs.add("Fields", r, f"Min ({eff_lo}) would be above Max ({eff_hi}) once combined with the template's limit")
                continue
            ignored = [n for n, val in (("Unit", v.get("Unit")), ("Required (yes/no)", v.get("Required (yes/no)")))
                       if val and (n == "Unit" and val != tf.get("unit", "") or n != "Unit" and
                                   yes_no("Fields", r, "Required", val, Errors(), True) != tf.get("required", True))]
            if ignored:
                errs.warn("Fields", r, f"{', '.join(ignored)} cannot be changed on an existing field in a pack v1; ignored. "
                          "Add it as a new field if you need a different one")
            if ov:
                reg["field_overrides"].setdefault(key, {}).update(ov)

    # Limits
    for r, v, _ in rows(wb, "Limits", errs):
        rid = v.get("Register id", "")
        if rid not in registers:
            errs.add("Limits", r, f"register '{rid}' is not defined on the Registers sheet")
            continue
        reg = registers[rid]
        tpl_rules = {x["id"]: x for x in templates[reg["from_template"]].get("rules", [])}
        rule_id = v.get("Rule id", "")
        if not SLUG.match(rule_id):
            errs.add("Limits", r, f"Rule id '{rule_id}' is not valid: small letters, digits, _ or -, starting with a letter")
            continue
        lo = num("Limits", r, "Min", v.get("Min", ""), errs)
        hi = num("Limits", r, "Max", v.get("Max", ""), errs)
        if lo is not None and hi is not None and lo > hi:
            errs.add("Limits", r, f"Min ({lo}) is above Max ({hi})")
            continue
        msgs = {k: v[h] for k, h in (("message_en", "Message EN"), ("message_hi", "Message HI")) if v.get(h)}
        if rule_id in tpl_rules:
            existing = tpl_rules[rule_id]
            if v.get("Field key") and v["Field key"] != existing["field"]:
                errs.add("Limits", r, f"rule '{rule_id}' is on field '{existing['field']}', not '{v['Field key']}'. Use a new Rule id to add another")
                continue
            if existing["op"] in ("is", "is_not") and (lo is not None or hi is not None):
                errs.add("Limits", r, f"rule '{rule_id}' is a yes/no or choice rule; it has no Min/Max. Change only its messages")
                continue
            ov = dict(msgs)
            if lo is not None:
                ov["min"] = lo
            if hi is not None:
                ov["max"] = hi
            if not ov:
                errs.add("Limits", r, f"rule '{rule_id}' exists in the template; give a Min, Max or message to change")
                continue
            reg["rule_overrides"].setdefault(rule_id, {}).update(ov)
            continue
        # a new rule
        if rule_id in {x["id"] for x in reg["add_rules"]}:
            errs.add("Limits", r, f"rule id '{rule_id}' is used twice in register '{rid}'")
            continue
        fkey = v.get("Field key", "")
        info = field_info(rid)
        if fkey not in info:
            errs.add("Limits", r, f"a new rule needs a Field key that exists in register '{rid}'. Got '{fkey}'. Fields: {', '.join(info)}")
            continue
        op = v.get("Op (optional)", "")
        if op and op not in OPS:
            errs.add("Limits", r, f"unknown Op '{op}'. Choose one of: {', '.join(sorted(OPS))}")
            continue
        if not op:
            if lo is not None and hi is not None:
                op = "outside"
            elif hi is not None:
                op = "above"
            elif lo is not None:
                op = "below"
            else:
                errs.add("Limits", r, "give a Min and/or Max (or Op and Value for yes/no and choice fields)")
                continue
        ftype = info[fkey]
        rule = {"id": rule_id, "field": fkey, "op": op, "action": "flag"}
        if op in NUMERIC_OPS:
            if ftype != "number":
                errs.add("Limits", r, f"'{op}' needs a number field; '{fkey}' is {ftype}")
                continue
            if op == "above" and hi is None or op == "below" and lo is None or op == "outside" and lo is None and hi is None:
                errs.add("Limits", r, f"'{op}' needs " + {"above": "a Max", "below": "a Min", "outside": "a Min or Max"}[op])
                continue
            if lo is not None:
                rule["min"] = lo
            if hi is not None:
                rule["max"] = hi
        else:
            raw_val = v.get("Value (is/is_not)", "")
            if raw_val == "":
                errs.add("Limits", r, f"'{op}' needs a Value")
                continue
            if ftype in ("number", "photo", "qr"):
                errs.add("Limits", r, f"'{op}' needs a choice, text or yes/no field; '{fkey}' is {ftype}")
                continue
            if ftype == "yes_no":
                val = yes_no("Limits", r, "Value", raw_val, errs, None)
                if val is None:
                    continue
            else:
                val = raw_val
            rule["value"] = val
        rule.update(msgs)
        reg["add_rules"].append(rule)

    # Stations
    station_ids = set()
    stations = []
    for r, v, _ in rows(wb, "Stations", errs):
        sid = v.get("Station id", "")
        if not SLUG.match(sid):
            errs.add("Stations", r, f"Station id '{sid}' is not valid: small letters, digits, _ or -, starting with a letter (press-1)")
            continue
        if sid in station_ids:
            errs.add("Stations", r, f"Station id '{sid}' is used twice")
            continue
        station_ids.add(sid)
        if not v.get("Name"):
            errs.add("Stations", r, "Name is empty")
            continue
        machines = []
        for m in split(v.get("Machines (comma list)", "")):
            name, _, hi = m.partition("=")
            machines.append({"name": name.strip(), "name_hi": hi.strip()})
        if len({m["name"] for m in machines}) != len(machines):
            errs.add("Stations", r, "machine names must be different from each other")
            continue
        regs = split(v.get("Registers (comma list)", ""))
        missing = [x for x in regs if x not in registers]
        if missing:
            errs.add("Stations", r, f"register(s) {', '.join(missing)} not defined on the Registers sheet")
            continue
        if not regs:
            errs.add("Stations", r, "a station needs at least one register")
            continue
        stations.append({"id": sid, "name": v["Name"], "name_hi": v.get("Hindi name", ""), "machines": machines, "registers": regs})
    if len(stations) > MAX["stations"]:
        errs.add("Stations", None, f"too many stations (max {MAX['stations']})")

    # People
    people, seen = [], set()
    for r, v, _ in rows(wb, "People", errs):
        role, name, email = v.get("Role", ""), v.get("Name", ""), v.get("Email (supervisor)", "")
        if role not in ROLES:
            errs.add("People", r, f"Role must be worker or supervisor, got '{role}'")
            continue
        if not name:
            errs.add("People", r, "Name is empty")
            continue
        if (role, name.lower()) in seen:
            errs.add("People", r, f"{role} '{name}' is listed twice")
            continue
        seen.add((role, name.lower()))
        person = {"role": role, "name": name}
        if role == "supervisor":
            if not email:
                errs.add("People", r, f"supervisor '{name}' needs an email")
                continue
            if not EMAIL.match(email):
                errs.add("People", r, f"'{email}' does not look like an email address")
                continue
            person["email"] = email
        elif email:
            errs.warn("People", r, f"workers do not use an email; '{email}' ignored")
        people.append(person)
    if len(people) > MAX["people"]:
        errs.add("People", None, f"too many people (max {MAX['people']})")

    # Words
    vocab = []
    for r, v, _ in rows(wb, "Words", errs):
        rid, fkey = v.get("Register id", ""), v.get("Field key", "")
        if rid not in registers:
            errs.add("Words", r, f"register '{rid}' is not defined on the Registers sheet")
            continue
        info = field_info(rid)
        if fkey not in info:
            errs.add("Words", r, f"field '{fkey}' is not in register '{rid}'. Fields: {', '.join(info)}")
            continue
        if not v.get("Value") or not v.get("Phrase (as spoken)"):
            errs.add("Words", r, "both Value and Phrase are needed")
            continue
        if len(v["Phrase (as spoken)"]) > 40:
            errs.add("Words", r, "Phrase is too long (max 40 characters)")
            continue
        vocab.append({"register": rid, "field": fkey, "value": v["Value"], "phrase": v["Phrase (as spoken)"]})
    if len(vocab) > MAX["vocabulary"]:
        errs.add("Words", None, f"too many lines (max {MAX['vocabulary']})")

    if errs.items:
        return None

    out_regs = []
    for reg in registers.values():
        slim = {k: val for k, val in reg.items() if val not in ({}, [])}
        out_regs.append(slim)
    pack["registers"] = out_regs
    pack["stations"] = stations
    pack["people"] = people
    pack["vocabulary"] = vocab
    pack.setdefault("factory", {})
    pack.setdefault("settings", {"audio_consent": False, "retention_days": 30})
    return pack


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Convert a filled intake workbook into a factory pack JSON.")
    ap.add_argument("workbook")
    ap.add_argument("-o", "--out", default="pack.json")
    args = ap.parse_args(argv)
    errs = Errors()
    try:
        pack = convert(args.workbook, errs)
    except FileNotFoundError:
        print(f"Cannot find {args.workbook}", file=sys.stderr)
        return 2
    except Exception as e:  # a corrupt or non-xlsx file
        print(f"Cannot read {args.workbook} as an Excel workbook: {e}", file=sys.stderr)
        return 2
    for w in errs.warnings:
        print("Warning - " + w, file=sys.stderr)
    if pack is None:
        for e in errs.items:
            print(e, file=sys.stderr)
        print(f"\n{len(errs.items)} problem(s). Fix them in the workbook and run again. No file written.", file=sys.stderr)
        return 1
    Path(args.out).write_text(json.dumps(pack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.out}: {len(pack['registers'])} registers, {len(pack['stations'])} stations, "
          f"{len(pack['people'])} people, {len(pack['vocabulary'])} words.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
