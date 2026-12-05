"""Honesty check properties: prose built only from tool figures passes; one foreign number does not."""
import json
from decimal import Decimal

import pytest
from hypothesis import given, settings, strategies as st

from server.agents.analyst import Rejected, _Evidence

PERIOD = "2026-12-04 to 2026-12-04 (IST)"
DEVANAGARI = str.maketrans("0123456789", "०१२३४५६७८९")
cfg = settings(max_examples=50, deadline=None)


def indian(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(([head] if head else []) + parts + [tail])


def renderings(value):
    """Ways a model might write one figure value."""
    out = {str(value), str(value).translate(DEVANAGARI)}
    if isinstance(value, int):
        out |= {f"{value:,}", indian(value), indian(value).translate(DEVANAGARI), f"{value}%", f"{value}.0"}
    else:
        out |= {f"{value}%", f"{value}0"}
    return sorted(out)


values = st.one_of(st.integers(0, 50_000_000),
                   st.tuples(st.integers(0, 100_000), st.integers(1, 99)).map(lambda t: float(f"{t[0]}.{t[1]:02d}")))


def evidence(figure_values):
    ev = _Evidence("oven-line")
    ev.figures = {f"F{i}": {"label": f"Oven rejects item", "value": v, "period": PERIOD}
                  for i, v in enumerate(figure_values, 1)}
    return ev


def reply(ev, prose):
    return json.dumps({"answer": prose, "figure_ids": list(ev.figures)}, ensure_ascii=False)


def nums(v):
    return {Decimal(str(v))}


@cfg
@given(st.lists(values, min_size=1, max_size=4), st.data())
def test_prose_from_the_figures_alone_passes(vals, data):
    ev = evidence(vals)
    parts = [data.draw(st.sampled_from(renderings(v))) for v in vals]
    prose = f"({PERIOD}) " + ", ".join(f"{p} rejects" for p in parts) + "."
    assert ev.response(reply(ev, prose))["answer"] == prose


@cfg
@given(st.lists(st.integers(0, 50_000_000), min_size=1, max_size=4), st.integers(0, 50_000_000), st.data())
def test_one_foreign_number_is_rejected_in_any_notation(vals, foreign, data):
    if Decimal(foreign) in {Decimal(v) for v in vals}:
        foreign += max(vals) + 1
    ev = evidence(vals)
    shown = data.draw(st.sampled_from(renderings(foreign)[:5] if foreign else [str(foreign)]))
    prose = f"({PERIOD}) " + ", ".join(str(v) for v in vals) + f" and also {shown} rejects."
    with pytest.raises(Rejected, match="not the value"):
        ev.response(reply(ev, prose))


@pytest.mark.parametrize("claim", ["१२३", "1,20,000", "12.5%", "९९.५", "1,00,00,000"])
def test_specific_foreign_notations_are_rejected(claim):
    ev = evidence([7])
    with pytest.raises(Rejected):
        ev.response(reply(ev, f"({PERIOD}) 7 rejects, plus {claim}."))


def test_indian_grouping_and_devanagari_of_the_same_value_pass():
    ev = evidence([120000, 12.5])
    prose = f"({PERIOD}) १,२०,००० and 1,20,000 rejects, 12.5% and १२.५."
    assert ev.response(reply(ev, prose))["figures"]
