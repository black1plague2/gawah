"""Value checking and rule evaluation (needs_review)."""
import pytest

from server.registers import engine
from server.registers.template import RegisterTemplate

from registers_fixtures import MAINTENANCE, PRESSURE, STATION

T = RegisterTemplate.model_validate(MAINTENANCE)
OK = {"machine": "Press 1", "repaired": True, "downtime_min": 20}


def check(values, template=T):
    return engine.validate_values(template, STATION, values)


def reasons(errors):
    return {(e["field"], e["reason"]) for e in errors}


def test_a_good_entry_is_cleaned_and_optional_fields_may_be_absent():
    clean, errors = check({**OK, "downtime_min": 20.0, "problem": "  belt snapped "})
    assert errors == [] and clean == {"machine": "Press 1", "repaired": True, "downtime_min": 20,
                                      "problem": "belt snapped"}
    assert isinstance(clean["downtime_min"], int)


@pytest.mark.parametrize("changes, expected", [
    ({"machine": "Press 9"}, {("machine", "unknown_choice")}),
    ({"downtime_min": -1}, {("downtime_min", "out_of_range")}),
    ({"downtime_min": 1441}, {("downtime_min", "out_of_range")}),
    ({"downtime_min": 2.5}, {("downtime_min", "not_whole")}),
    ({"downtime_min": "20"}, {("downtime_min", "not_a_number")}),
    ({"downtime_min": True}, {("downtime_min", "not_a_number")}),
    ({"downtime_min": float("nan")}, {("downtime_min", "not_a_number")}),
    ({"repaired": "yes"}, {("repaired", "not_yes_no")}),
    ({"problem": 5}, {("problem", "not_text")}),
    ({"problem": "x" * 501}, {("problem", "too_long")}),
    ({"severity": "medium"}, {("severity", "unknown_choice")}),
    ({"surprise": 1}, {("surprise", "unknown_field")}),
])
def test_bad_values_name_the_field(changes, expected):
    _, errors = check({**OK, **changes})
    assert reasons(errors) == expected


@pytest.mark.parametrize("missing", ["machine", "repaired", "downtime_min"])
def test_required_fields_are_required(missing):
    values = {k: v for k, v in OK.items() if k != missing}
    assert reasons(check(values)[1]) == {(missing, "required")}
    assert reasons(check({**values, missing: None})[1]) == {(missing, "required")}


def test_choices_can_come_from_the_stations_machines():
    machines = engine.choice_options(T.field("machine"), STATION)
    assert [(c.value, c.label_hi) for c in machines] == [("Press 1", "प्रेस 1"), ("Press 2", "प्रेस 2")]


def test_photo_and_qr_fields():
    t = RegisterTemplate.model_validate({"id": "check", "name_en": "Check", "fields": [
        {"key": "pic", "label_en": "Photo", "type": "photo"}, {"key": "tag", "label_en": "Tag", "type": "qr"}]})
    assert check({"pic": "/photos/" + "a" * 32 + ".jpg", "tag": "MC-03"}, t)[1] == []
    assert reasons(check({"pic": "http://elsewhere/x.jpg", "tag": "MC-03"}, t)[1]) == {("pic", "bad_photo")}
    assert reasons(check({"pic": "/photos/" + "a" * 32 + ".jpg", "tag": "x" * 201}, t)[1]) == {("tag", "too_long")}


@pytest.mark.parametrize("minutes, repaired, fired, status", [
    (20, True, [], "saved"),
    (60, True, [], "saved"),  # at the limit is fine
    (61, True, ["long_stop"], "needs_review"),
    (20, False, ["not_repaired"], "saved"),  # a flag alone does not hold the entry
    (90, False, ["long_stop", "not_repaired"], "needs_review"),
])
def test_rules_fire_and_only_review_rules_hold_the_entry(minutes, repaired, fired, status):
    values = {**OK, "downtime_min": minutes, "repaired": repaired}
    rules = engine.fired_rules(T, values)
    assert [r.id for r in rules] == fired
    assert engine.entry_status(rules) == status


@pytest.mark.parametrize("op_rule, value, fires", [
    ({"op": "outside", "min": 10, "max": 20}, 9, True), ({"op": "outside", "min": 10, "max": 20}, 10, False),
    ({"op": "outside", "min": 10, "max": 20}, 20, False), ({"op": "outside", "min": 10, "max": 20}, 21, True),
    ({"op": "outside", "min": 10}, 100, False), ({"op": "outside", "max": 20}, 5, False),
    ({"op": "above", "max": 5}, 5, False), ({"op": "above", "max": 5}, 6, True),
    ({"op": "below", "min": 5}, 5, False), ({"op": "below", "min": 5}, 4, True),
])
def test_numeric_rule_edges(op_rule, value, fires):
    t = RegisterTemplate.model_validate({"id": "r", "name_en": "R", "fields": [
        {"key": "x", "label_en": "X", "type": "number"}], "rules": [{"id": "rule1", "field": "x", **op_rule}]})
    assert bool(engine.fired_rules(t, {"x": value})) is fires


def test_a_rule_about_a_missing_value_cannot_fire():
    assert engine.fired_rules(T, {"machine": "Press 1", "repaired": True}) == []


@pytest.mark.parametrize("witness, status", [(["match"], "saved"), (["mismatch"], "needs_review"),
                                              (["unreadable"], "needs_review"), (["match", "mismatch"], "needs_review"),
                                              ([], "saved")])
def test_a_dial_that_disagrees_or_cannot_be_read_holds_the_entry(witness, status):
    assert engine.entry_status([], witness) == status


def test_pressure_rules_use_the_template_not_the_temperature():
    p = RegisterTemplate.model_validate(PRESSURE)
    assert engine.entry_status(engine.fired_rules(p, {"pressure": 14, "approved": True})) == "needs_review"
    assert engine.entry_status(engine.fired_rules(p, {"pressure": 8, "approved": True})) == "saved"


def test_machine_choice_falls_back_to_the_station_name():
    from server.registers import builtin, engine
    field = next(f for f in builtin.PRODUCTION.fields if f.key == "machine")
    options = engine.choice_options(field, {"name": "Bare Press", "name_hi": "", "machines": []})
    assert [o.value for o in options] == ["Bare Press"]
    assert engine.choice_options(field, {"name": "X", "machines": [{"name": "M1"}]})[0].value == "M1"
