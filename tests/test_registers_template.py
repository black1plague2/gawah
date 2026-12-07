"""Register template validation: what a template may say, and what it may not."""
import copy

import pytest
from pydantic import ValidationError

from server.registers import builtin
from server.registers.template import RegisterTemplate

from registers_fixtures import MAINTENANCE, PRESSURE


def load(**changes):
    data = copy.deepcopy(MAINTENANCE)
    data.update(changes)
    return RegisterTemplate.model_validate(data)


def test_sample_and_builtin_templates_are_valid():
    for data in (MAINTENANCE, PRESSURE):
        assert RegisterTemplate.model_validate(data).confirm_required is True
    assert builtin.PRODUCTION.version == 1 and builtin.PRODUCTION.id == "production"
    assert [f.key for f in builtin.PRODUCTION.fields] == ["batch_no", "machine", "temperature_c", "rejects"]


def test_choices_may_be_plain_strings():
    t = load(fields=[{"key": "grade", "label_en": "Grade", "type": "choice", "choices": ["A", "B"]}], rules=[])
    assert [c.value for c in t.fields[0].choices] == ["A", "B"]


@pytest.mark.parametrize("mutate, message", [
    (lambda d: d["fields"].append(copy.deepcopy(d["fields"][0])), "field keys must be different"),
    (lambda d: d["rules"].append(copy.deepcopy(d["rules"][0])), "rule ids must be different"),
    (lambda d: d["rules"][0].update(field="nope"), "unknown field"),
    (lambda d: d["rules"][0].update(field="machine"), "needs a number field"),
    (lambda d: d["rules"][1].update(value="x"), "yes/no field with true or false"),
    (lambda d: d["rules"].append({"id": "r3", "field": "severity", "op": "is", "value": "medium"}), "not one of the choices"),
    (lambda d: d["rules"].append({"id": "r3", "field": "downtime_min", "op": "above"}), "above needs max"),
    (lambda d: d["rules"].append({"id": "r3", "field": "downtime_min", "op": "outside"}), "outside needs min or max"),
    (lambda d: d["fields"][4].update(choices=[]), "needs choices"),
    (lambda d: d["fields"][3].update(choices=["a"]), "only a choice field has choices"),
    (lambda d: d["fields"][0].update(choices=["a"]), "not both"),
    (lambda d: d["fields"][3].update(min=10, max=5), "min is above max"),
    (lambda d: d["fields"][2].update(min=1), "for number fields"),
    (lambda d: d["fields"][1].update(spoken_units=["x"]), "spoken_units are for number fields"),
    (lambda d: d["fields"][3].update(witness="dial", integer=False), "whole-number"),
    (lambda d: d["fields"][0].update(key="Bad Key"), "key"),
    (lambda d: d.update(fields=[]), "fields"),
    (lambda d: d.update(confirm_required=False), "confirm_required must stay true"),
    (lambda d: d.update(surprise=1), "surprise"),
    (lambda d: d["fields"][4].update(choices=["a", "a"]), "must be different"),
])
def test_bad_templates_are_refused(mutate, message):
    data = copy.deepcopy(MAINTENANCE)
    mutate(data)
    with pytest.raises(ValidationError) as caught:
        RegisterTemplate.model_validate(data)
    assert message in str(caught.value)


def test_a_template_is_bounded():
    many = [{"key": f"f{i}", "label_en": "x", "type": "text"} for i in range(41)]
    with pytest.raises(ValidationError):
        load(fields=many, rules=[])
    with pytest.raises(ValidationError):
        load(name_en="x" * 81)


def test_production_template_takes_the_stations_own_limits():
    station = {"limits": {"temperature_c": {"min": 100, "max": 120}, "rejects": {"max": 2}}}
    t = builtin.for_station(builtin.PRODUCTION, station)
    rules = {r.id: r for r in t.rules}
    assert (rules["temp_out_of_limit"].min, rules["temp_out_of_limit"].max) == (100, 120)
    assert rules["rejects_over_limit"].max == 2
    assert builtin.for_station(builtin.PRODUCTION, None) is builtin.PRODUCTION  # no limits: unchanged
