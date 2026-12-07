"""The intake workbook and its converter (tools/intake): fill a workbook, get a factory pack, get clear errors."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


maker = _load("make_intake_template", "tools/intake/make_intake_template.py")
conv = _load("intake_to_pack", "tools/intake_to_pack.py")


def put(ws, row, values):
    for i, v in enumerate(values, start=1):
        ws.cell(row, i, v)


def clear_example(wb):
    for ws in wb.worksheets:
        for c in ws[3]:
            c.value = None


@pytest.fixture
def template(tmp_path):
    return maker.build(tmp_path / "t.xlsx")


def fill(template, tmp_path, tweak=None):
    wb = load_workbook(template)
    clear_example(wb)
    put(wb["Factory"], 3, ["Shree Plastics", "श्री प्लास्टिक्स", "A,B,C", "no", 30])
    put(wb["Registers"], 3, ["moulding_log", "production", "Moulding log", "मोल्डिंग रजिस्टर"])
    put(wb["Registers"], 4, ["qc_log", "quality_control", "QC log", ""])
    # Fields cols: reg, key, new key, EN, HI, type, unit, min, max, required, aliases, choices
    put(wb["Fields"], 3, ["moulding_log", "temperature_c", "", "Barrel temp", "बैरल तापमान", "", "", 0, 400, "", "barrel, बैरल"])
    put(wb["Fields"], 4, ["moulding_log", "new", "mould_id", "Mould id", "", "text", "", "", "", "yes", "", ""])
    # Limits cols: reg, rule, field, min, max, EN, HI
    put(wb["Limits"], 3, ["moulding_log", "temp_out_of_limit", "", 210, 240, "Barrel temp outside 210-240 °C", "बैरल तापमान 210-240 से बाहर"])
    put(wb["Stations"], 3, ["press-1", "Press 1", "प्रेस 1", "Press 1A=प्रेस 1A, Press 1B", "moulding_log"])
    put(wb["Stations"], 4, ["qc-1", "QC bench", "", "", "qc_log"])
    put(wb["People"], 3, ["worker", "Ramesh"])
    put(wb["People"], 4, ["worker", "Mahesh"])
    put(wb["People"], 5, ["supervisor", "Suresh", "suresh@client.example"])
    put(wb["Words"], 3, ["moulding_log", "machine", "Press 1A", "pehla press"])
    put(wb["Words"], 4, ["moulding_log", "machine", "Press 1B", "doosra press"])
    if tweak:
        tweak(wb)
    p = tmp_path / "filled.xlsx"
    wb.save(p)
    return p


def run(path):
    errs = conv.Errors()
    return conv.convert(path, errs), errs


def test_template_has_the_spec_sheets_and_instructions(template):
    wb = load_workbook(template)
    assert wb.sheetnames == ["Factory", "Stations", "Registers", "Fields", "Limits", "People", "Words", "Lists"]
    lists = wb["Lists"]
    assert lists.sheet_state == "hidden"
    assert len([c for c in lists["A"] if c.value]) == len(maker.TEMPLATE_IDS) == 21  # every starter template
    for ws in wb.worksheets[:-1]:
        assert ws["A1"].value and len(ws["A1"].value) > 30
        assert ws.freeze_panes == "A3"
        assert ws["A3"].font.italic
        assert any(str(c.value).startswith("EXAMPLE") for c in ws[3])
    assert wb["Registers"].data_validations.dataValidation


def test_blank_template_only_complains_about_the_missing_factory(template):
    pack, errs = run(template)
    assert pack is None
    assert errs.items == ["Sheet 'Factory', row 3: fill one row: the factory name (delete the EXAMPLE row)"]


def test_filled_workbook_gives_the_spec_pack(template, tmp_path):
    pack, errs = run(fill(template, tmp_path))
    assert errs.items == []
    assert pack["pack_version"] == 1
    assert pack["factory"] == {"name": "Shree Plastics", "name_hi": "श्री प्लास्टिक्स", "shifts": ["A", "B", "C"]}
    assert pack["settings"] == {"audio_consent": False, "retention_days": 30}
    moulding = pack["registers"][0]
    assert moulding["from_template"] == "production" and moulding["id"] == "moulding_log"
    assert moulding["name_en"] == "Moulding log" and moulding["name_hi"] == "मोल्डिंग रजिस्टर"
    assert moulding["field_overrides"] == {"temperature_c": {"label_en": "Barrel temp", "label_hi": "बैरल तापमान",
                                                             "min": 0, "max": 400, "add_spoken_aliases": ["barrel", "बैरल"]}}
    assert moulding["add_fields"] == [{"key": "mould_id", "label_en": "Mould id", "label_hi": "", "type": "text", "required": True}]
    assert moulding["rule_overrides"] == {"temp_out_of_limit": {"min": 210, "max": 240,
                                                                "message_en": "Barrel temp outside 210-240 °C",
                                                                "message_hi": "बैरल तापमान 210-240 से बाहर"}}
    assert pack["registers"][1]["from_template"] == "quality_control"
    assert pack["stations"][0] == {"id": "press-1", "name": "Press 1", "name_hi": "प्रेस 1",
                                   "machines": [{"name": "Press 1A", "name_hi": "प्रेस 1A"}, {"name": "Press 1B", "name_hi": ""}],
                                   "registers": ["moulding_log"]}
    assert pack["people"] == [{"role": "worker", "name": "Ramesh"}, {"role": "worker", "name": "Mahesh"},
                              {"role": "supervisor", "name": "Suresh", "email": "suresh@client.example"}]
    assert pack["vocabulary"][0] == {"register": "moulding_log", "field": "machine", "value": "Press 1A", "phrase": "pehla press"}
    assert len(pack["vocabulary"]) == 2


def test_new_limit_becomes_add_rule(template, tmp_path):
    def tweak(wb):
        put(wb["Limits"], 4, ["moulding_log", "mould_pressure_high", "quantity", "", 900, "Too many", ""])
        put(wb["Limits"], 5, ["qc_log", "not_approved", "approved", "", "", "Not approved", "", "is", "no"])
    pack, errs = run(fill(template, tmp_path, tweak))
    assert errs.items == []
    assert pack["registers"][0]["add_rules"] == [{"id": "mould_pressure_high", "field": "quantity", "op": "above",
                                                  "action": "flag", "max": 900, "message_en": "Too many"}]
    assert pack["registers"][1]["add_rules"][0]["value"] is False


def test_example_and_blank_rows_ignored(template, tmp_path):
    def tweak(wb):
        put(wb["People"], 3, ["worker", "Ramesh", "", "EXAMPLE – delete"])  # an example row left in place
        put(wb["People"], 6, [None, None])
    pack, errs = run(fill(template, tmp_path, tweak))
    assert errs.items == []
    assert [p["name"] for p in pack["people"]] == ["Mahesh", "Suresh"]


def test_no_pin_or_password_anywhere(template, tmp_path):
    pack, _ = run(fill(template, tmp_path))
    text = json.dumps(pack).lower()
    assert "pin" not in text.replace("pinned", "") and "password" not in text

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                assert "pin" not in k.lower() and "password" not in k.lower()
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(pack)


@pytest.mark.parametrize("sheet,row,values,expect", [
    ("Registers", 5, ["x_log", "nope", "X", ""], "Sheet 'Registers', row 5: unknown template 'nope'"),
    ("Registers", 5, ["Bad Id", "production", "X", ""], "Sheet 'Registers', row 5: Register id 'Bad Id' is not valid"),
    ("Registers", 5, ["qc_log", "production", "X", ""], "Sheet 'Registers', row 5: Register id 'qc_log' is used twice"),
    ("Stations", 5, ["press-1", "Dup", "", "", "moulding_log"], "Sheet 'Stations', row 5: Station id 'press-1' is used twice"),
    ("Stations", 5, ["Bad Slug", "X", "", "", "moulding_log"], "Sheet 'Stations', row 5: Station id 'Bad Slug' is not valid"),
    ("Stations", 5, ["p2", "P2", "", "", "ghost_log"], "Sheet 'Stations', row 5: register(s) ghost_log not defined"),
    ("Fields", 5, ["moulding_log", "temperature_c", "", "", "", "", "", 50, 10], "Sheet 'Fields', row 5: Min (50) is above Max (10)"),
    ("Fields", 5, ["moulding_log", "new", "z", "Z", "", "banana"], "Sheet 'Fields', row 5: unknown field type 'banana'"),
    ("Fields", 5, ["moulding_log", "nonsense", "", "Z"], "Sheet 'Fields', row 5: 'nonsense' is not a field of template 'production'"),
    ("Fields", 5, ["ghost", "new", "z", "Z", "", "text"], "Sheet 'Fields', row 5: register 'ghost' is not defined"),
    ("Fields", 5, ["moulding_log", "new", "c", "C", "", "choice"], "Sheet 'Fields', row 5: a choice field needs Choices"),
    ("Limits", 5, ["moulding_log", "r1", "temperature_c", 300, 100, "", ""], "Sheet 'Limits', row 5: Min (300) is above Max (100)"),
    ("Limits", 5, ["moulding_log", "r1", "ghost_field", "", 5], "Sheet 'Limits', row 5: a new rule needs a Field key that exists"),
    ("People", 6, ["supervisor", "NoMail", ""], "Sheet 'People', row 6: supervisor 'NoMail' needs an email"),
    ("People", 6, ["supervisor", "Bad", "not-an-email"], "Sheet 'People', row 6: 'not-an-email' does not look like an email"),
    ("People", 6, ["manager", "X", ""], "Sheet 'People', row 6: Role must be worker or supervisor"),
    ("Words", 5, ["moulding_log", "ghost", "A", "b"], "Sheet 'Words', row 5: field 'ghost' is not in register 'moulding_log'"),
])
def test_validation_errors_name_sheet_and_row(template, tmp_path, sheet, row, values, expect):
    pack, errs = run(fill(template, tmp_path, lambda wb: put(wb[sheet], row, values)))
    assert pack is None
    assert any(e.startswith(expect) for e in errs.items), errs.items


def test_cli_writes_pack_and_fails_with_nonzero(template, tmp_path, capsys):
    good = fill(template, tmp_path)
    out = tmp_path / "pack.json"
    assert conv.main([str(good), "-o", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["pack_version"] == 1
    bad = tmp_path / "bad"
    bad.mkdir()
    badfile = fill(template, bad, lambda wb: put(wb["Stations"], 5, ["p2", "P2", "", "", "ghost_log"]))
    out2 = tmp_path / "pack2.json"
    assert conv.main([str(badfile), "-o", str(out2)]) == 1
    assert not out2.exists()
    assert "Sheet 'Stations', row 5" in capsys.readouterr().err
    assert conv.main([str(tmp_path / "missing.xlsx")]) == 2


def test_template_field_override_ignores_unit_with_warning(template, tmp_path):
    pack, errs = run(fill(template, tmp_path, lambda wb: put(wb["Fields"], 5, ["moulding_log", "rejects", "", "", "", "", "boxes"])))
    assert errs.items == [] and len(errs.warnings) == 1
    assert "rejects" not in pack["registers"][0]["field_overrides"]


def test_committed_template_is_current(tmp_path):
    fresh = load_workbook(maker.build(tmp_path / "f.xlsx"))
    committed = load_workbook(ROOT / "tools" / "intake" / "intake-template.xlsx")
    assert committed.sheetnames == fresh.sheetnames
    for name in fresh.sheetnames:
        assert [c.value for c in committed[name][2]] == [c.value for c in fresh[name][2]]
