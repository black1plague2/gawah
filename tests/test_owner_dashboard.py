"""Owner dashboard: card numbers from real entries, empty state, tenancy, roles, honesty check, handover, /audit."""
import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from registers_fixtures import MAINTENANCE, STATION as BASE_STATION
from server.agents import analyst
from server.api import limits
from server.auth import passwords
from server.owner import summary
from tests.test_accounts import PASSWORD, add_worker, email, new_client, post, signup, station_phone

STATION = {**BASE_STATION, "register_ids": ["production", "maintenance"]}


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("GAWAH_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(passwords, "N", 2 ** 10)
    monkeypatch.setenv("GAWAH_SESSION_SECRET", "owner-secret-" + "x" * 40)
    monkeypatch.setenv("GAWAH_AUTH_REQUIRED", "1")
    monkeypatch.setenv("GAWAH_DEMO_PUBLIC", "0")
    monkeypatch.setattr(limits, "writes", limits.WriteLimiter())
    monkeypatch.setattr(limits, "signed_writes", limits.SignedWriteLimiter())
    monkeypatch.setattr(analyst, "_ready", lambda: False)


def factory(name="Acme"):
    owner, _, _ = signup(factory_name=name)
    assert post(owner, "/api/registers", MAINTENANCE).status_code == 201
    assert post(owner, "/api/stations", STATION).status_code == 201
    return owner


def post_entry(client, body, key):
    token = client.get("/api/auth/me").json()["csrf"]
    return client.post("/api/entries", json=body, headers={"X-CSRF-Token": token, "Idempotency-Key": key})


def add_entry(client, **values):
    body = {"register_id": "maintenance", "station_id": "line-3",
            "values": {"machine": "Press 1", "repaired": True, "downtime_min": 10, **values}}
    add_entry.n += 1
    r = post_entry(client, body, f"owner-test-{add_entry.n}")
    assert r.status_code == 201, r.text
    return r.json()

add_entry.n = 0


def get(client, url="/api/owner/summary"):
    r = client.get(url)
    assert r.status_code == 200, r.text
    return r.json()


def test_empty_factory_shows_no_data_yet_never_zeroes():
    data = get(factory())
    assert data["has_data"] is False
    assert data["records_today"] is None and data["rejection_rate"] is None
    assert data["downtime_minutes"] is None and data["pending_reviews"] is None
    assert data["by_machine"] == [] and data["needs_attention"] == [] and data["review_queue"] == []
    assert data["accuracy"]["has_data"] is False


def test_cards_come_from_the_seeded_entries():
    owner = factory()
    add_entry(owner, downtime_min=10)
    add_entry(owner, machine="Press 2", downtime_min=20)
    add_entry(owner, machine="Press 2", downtime_min=90)  # above 60: needs review
    data = get(owner)
    assert data["records_today"] == 3
    assert data["downtime_minutes"] == 120
    assert data["pending_reviews"] == 1
    assert data["rejection_rate"] is None  # the maintenance register has no rejects field
    machines = {m["machine"]: m for m in data["by_machine"]}
    assert machines["Press 1"]["today"] == 1 and machines["Press 2"]["today"] == 2
    assert machines["Press 2"]["week"] == 2
    attention = data["needs_attention"]
    assert len(attention) == 1 and attention[0]["register_label"] == "Maintenance v1"
    assert attention[0]["entry_url"].startswith("/audit?date=")
    assert [q["register_label"] for q in data["review_queue"]] == ["Maintenance v1"]


def test_rejection_rate_only_counts_registers_with_a_rejects_field():
    owner = factory()
    body = {"register_id": "production", "station_id": "line-3",
            "values": {"batch_no": 7, "machine": "Press 1", "temperature_c": 180, "rejects": 9}}
    assert post_entry(owner, body, "owner-prod-1").status_code == 201
    add_entry(owner)
    rr = get(owner)["rejection_rate"]
    assert rr["records"] == 1 and rr["total_rejects"] == 9 and rr["over_target_count"] == 1


def test_second_factory_sees_nothing():
    a, b = factory("Acme"), factory("Other")
    add_entry(a)
    assert get(a)["records_today"] == 1
    other = get(b)
    assert other["records_today"] is None and other["by_machine"] == [] and other["review_queue"] == []
    assert get(b, "/api/rows.json")["entries"] == []
    assert get(a, "/api/rows.json")["entries"][0]["register_label"] == "Maintenance v1"


def test_roles_supervisor_ok_worker_and_anonymous_refused():
    owner = factory()
    sup_mail = email()
    assert post(owner, "/api/users", {"role": "supervisor", "name": "Kiran", "email": sup_mail,
                                      "password": PASSWORD}).status_code == 201
    sup = new_client()
    assert post(sup, "/api/auth/login", {"email": sup_mail, "password": PASSWORD}).status_code == 200
    assert sup.get("/api/owner/summary").status_code == 200

    wid = add_worker(owner, "Ravi", "2580")
    worker = station_phone(owner)
    assert post(worker, "/api/auth/worker-login", {"worker_id": wid, "pin": "2580"}).status_code == 200
    assert worker.get("/api/owner/summary").status_code == 403
    assert post(worker, "/api/owner/daily-summary", {"lang": "en"}).status_code == 403
    anon = new_client()
    assert anon.get("/api/owner/summary").status_code == 401
    assert anon.get("/owner", follow_redirects=False).status_code == 303  # the page itself is for signed-in people
    assert worker.get("/owner").status_code == 403


def test_page_has_no_inline_script_and_loads_auth():
    html = factory().get("/owner").text.lower()
    assert 'src="/shared/auth.js"' in html
    assert "<style" not in html and " onclick=" not in html
    assert html.count("<script") == html.count("<script src=") + html.count('<script type="module" src=')
    assert 'href="/accuracy"' in html


def test_daily_summary_template_uses_only_real_numbers_and_sends_nothing():
    owner = factory()
    add_entry(owner, downtime_min=15)
    r = post(owner, "/api/owner/daily-summary", {"lang": "en"})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "template" and len(body["lines"]) == 5
    assert "1" in body["lines"][0] and "15 minutes" in body["lines"][2]


@pytest.fixture
def model(monkeypatch):
    state = {"replies": []}
    monkeypatch.setattr(analyst, "_ready", lambda: True)

    @asynccontextmanager
    async def runner(functions, prompt="analyst.md"):
        state["prompt"] = prompt
        yield SimpleNamespace(session_service=SimpleNamespace(create_session=AsyncMock()))

    async def turn(_runner, _session, text):
        state["message"] = text
        return state["replies"].pop(0)

    monkeypatch.setattr(analyst, "build_runner", runner)
    monkeypatch.setattr(analyst, "_turn", turn)
    return state


def model_lines(facts, **swap):
    evidence = analyst._Evidence(None)
    figures = evidence.register(facts["figures"])
    period = facts["period"]
    lines = [f"Records logged today: 1 in {period}.", "One entry needs attention.",
             "Recorded downtime today: 15 minutes.", "No supervisor reviews are pending.",
             "Suggested check: walk the line before the next shift."]
    text = "\n".join(lines)
    for old, new in swap.items():
        text = text.replace(old.replace("_", " "), new)
    return json.dumps({"answer": text, "figure_ids": [f["id"] for f in figures]})


def test_honesty_check_accepts_real_numbers_and_rejects_an_invented_one(model, monkeypatch):
    owner = factory()
    add_entry(owner, downtime_min=15)
    from server.tenancy import DEFAULT_FACTORY  # noqa: F401  (factory id is read from the signed session)
    me = owner.get("/api/auth/me").json()
    fid = me["factory"]["id"]
    facts = summary._daily_summary_facts(fid)

    model["replies"] = [model_lines(facts)]
    good = asyncio.run(summary.generate_daily_summary(fid, "en"))
    assert good["source"] == "model" and len(good["lines"]) == 5
    assert model["prompt"] == "analyst_daily_summary.md"

    model["replies"] = [model_lines(facts, **{"Records logged today: 1": "Records logged today: 41"})] * 2
    bad = asyncio.run(summary.generate_daily_summary(fid, "en"))
    assert bad["source"] == "template" and "41" not in "".join(bad["lines"])


def test_handover_works_for_a_non_production_register():
    owner = factory()
    add_entry(owner, machine="Press 2", downtime_min=90, problem="belt")
    r = post(owner, "/api/analyst/handover", {"station_id": "line-3", "register_id": "maintenance", "lang": "en"})
    assert r.status_code == 200, r.text
    lines = r.json()["lines"]
    assert len(lines) == 5 and "Maintenance" in lines[0] and "1" in lines[0]
    assert "belt" in lines[3] and "90" in lines[3]
    assert post(owner, "/api/analyst/handover", {"register_id": "nope"}).status_code == 422
    assert post(owner, "/api/analyst/handover", {"station_id": "nope"}).status_code == 422


def test_audit_json_lists_entries_with_register_name_and_version():
    owner = factory()
    entry = add_entry(owner)
    data = get(owner, "/api/rows.json")
    assert [e["id"] for e in data["entries"]] == [entry["id"]]
    e = data["entries"][0]
    assert e["register_name"] == "Maintenance" and e["register_version"] == 1 and e["seal_hash"]
    assert [r["kind"] for r in data["records"]] == ["entry"]
    page = owner.get("/audit").text
    assert 'id="entry-rows"' in page and "Register" in page


def test_supervisor_can_approve_an_entry_that_needs_review_and_the_queue_clears():
    owner = factory()
    entry = add_entry(owner, downtime_min=90)
    assert get(owner)["pending_reviews"] == 1
    r = post(owner, f"/api/entries/{entry['id']}/review", {"decision": "approve", "reviewer": "Asha"})
    assert r.status_code == 200, r.text
    after = get(owner)
    assert after["pending_reviews"] == 0 and after["review_queue"] == []
    assert post(owner, f"/api/entries/{entry['id']}/review",
                {"decision": "approve", "reviewer": "Asha"}).status_code == 409


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_a_reviewed_entry_leaves_the_needs_attention_list(decision):
    owner = factory()
    entry = add_entry(owner, downtime_min=90)
    assert [a["id"] for a in get(owner)["needs_attention"]] == [entry["id"]]
    r = post(owner, f"/api/entries/{entry['id']}/review", {"decision": decision})
    assert r.status_code == 200, r.text
    assert get(owner)["needs_attention"] == []


def test_entry_summary_puts_the_field_that_broke_a_limit_first():
    from types import SimpleNamespace
    from server.owner.summary import _entry_summary_text
    tpl = SimpleNamespace(rules=[SimpleNamespace(id="temp_out_of_limit", field="temperature_c")])
    entry = {"id": 7, "flags": ["temp_out_of_limit"],
             "values": {"batch_no": 502, "quantity": 150, "machine": "Press 1", "rejects": 1, "temperature_c": 260}}
    text = _entry_summary_text(entry, tpl)
    assert text.startswith("temperature_c: 260")
    assert _entry_summary_text({"id": 8, "values": {"a": 1}}) == "a: 1"
