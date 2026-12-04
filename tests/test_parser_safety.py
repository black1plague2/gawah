"""Parser safety: an unsure or negated answer must never turn into a number or a yes."""
import pytest

from server import config
from server.domain import parser


def P(text, **kw):
    return parser.parse(text, config.STATION, config.PROMPTS, **kw)["fields"]


def rejects_answer(text):
    return P(text, expect="rejects", draft={"batch_no": 1, "machine": "Oven 1", "temperature_c": 180})["rejects"]


@pytest.mark.parametrize("text", ["nahi pata", "pata nahi", "maloom nahi", "nahin pata", "पता नहीं"])
def test_unsure_reject_answer_stays_missing(text):
    assert rejects_answer(text) is None


@pytest.mark.parametrize("text", ["koi nahi", "koi reject nahi", "zero reject", "nahi"])
def test_real_zero_rejects_still_zero(text):
    assert rejects_answer(text) == 0


@pytest.mark.parametrize("text", ["no reject", "no rejects", "reject koi nahi", "reject bilkul nahi", "nahi reject"])
def test_no_reject_phrases_are_zero(text):
    assert P(f"batch 5, oven 2, 180 degree, {text}")["rejects"] == 0


@pytest.mark.parametrize("text,value", [
    ("sawa sau degree", 125), ("paune do sau degree", 175), ("dedh sau degree", 150),
    ("dhai sau degree", 250), ("saadhe teen sau degree", 350),
])
def test_colloquial_hundreds(text, value):
    assert P(f"batch 5, oven 2, {text}, 1 reject")["temperature_c"] == value


@pytest.mark.parametrize("text", ["not ok", "not okay", "ok nahi", "nahi ok", "not yes"])
def test_negated_confirm_is_never_yes(text):
    assert parser.confirm(text) != "yes"


def test_confirm_plain_still_works():
    assert parser.confirm("ok") == "yes"
    assert parser.confirm("haan") == "yes"
    assert parser.confirm("nahi") == "no"


def test_regressions():
    assert P("koi reject nahi, batch 5, oven 2, 180 degree")["rejects"] == 0
    assert P("batch 5, oven 2, 180 degree, zero reject")["rejects"] == 0
    assert P("batch 5, oven 2, nau degree, 1 reject")["temperature_c"] == 9
    assert P("batch no 5, oven 2, 180 degree, 1 reject")["batch_no"] == 5
    assert P("Batch pachchis, oven do, do sau das degree, do reject") == \
        {"batch_no": 25, "machine": "Oven 2", "temperature_c": 210, "rejects": 2}
    assert P("Batch 14, oven 2, 180 degree, 3 reject") == \
        {"batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 3}
