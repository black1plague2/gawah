"""Gujarati language pack (beta): the test table and confirm cases of the language research (A4),
through `/api/parse` and `/api/confirm` with `lang: "gu"`, and its generated number table.

Expected values are typed from the research table, never computed by the parser. The sentences were
written without a native speaker; the pack is marked beta for that reason.
"""
import hashlib
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server import config
from server.domain import parser
from server.main import app
from tools import gen_numbers

client = TestClient(app)
ROOT = Path(__file__).resolve().parent.parent
CLDR = ROOT / "tools" / "cldr" / "release-49"
NO_FLAGS = {"temp_out_of_limit": False, "rejects_over_limit": False}


def F(b, m, t, r):
    return {"batch_no": b, "machine": m, "temperature_c": t, "rejects": r}


def post(text, lang="gu", draft=None, expect=None):
    r = client.post("/api/parse", json={"station_id": "oven-line", "text": text, "draft": draft,
                                        "expect": expect, "lang": lang})
    assert r.status_code == 200, r.text
    return r.json()


# (row, utterance, draft, expect, status, fields, ask, suggested machine)
GU_ROWS = [
    (1, "બેચ ચૌદ, ઓવન બે, એક સો એંસી ડિગ્રી, ત્રણ રિજેક્ટ", None, None, "complete", F(14, "Oven 2", 180, 3), None, None),
    (2, "બેચ 14 ઓવન 2 180 ડિગ્રી 3 રિજેક્ટ", None, None, "complete", F(14, "Oven 2", 180, 3), None, None),
    (3, "batch 14 ઓવન 2 180 degree 3 reject", None, None, "complete", F(14, "Oven 2", 180, 3), None, None),
    (4, "batch fifteen, oven એક, બે સો દસ degree, બે reject", None, None, "complete", F(15, "Oven 1", 210, 2), None, None),
    (5, "બેચ સોળ, ઓવન બે, ચાર રિજેક્ટ", None, None, "need_field", F(16, "Oven 2", None, 4), "temperature_c", None),
    (6, "એકસો પંચોતેર", F(16, "Oven 2", None, 4), "temperature_c", "complete", F(16, "Oven 2", 175, 4), None, None),
    (7, "બેચ વીસ, ઓવન એક, નવ સો ડિગ્રી, બે રિજેક્ટ", None, None, "need_field", F(20, "Oven 1", None, 2), "temperature_c", None),
    (8, "બેચ અઢાર, ઓવન ત્રણ, એક સો એંસી ડિગ્રી, એક રિજેક્ટ", None, None, "confirm_machine", F(18, None, 180, 1), None, "Oven 2"),
    (9, "બેચ બાવીસ, ઓવન એક, એક સો સાઠ ડિગ્રી, કોઈ રિજેક્ટ નથી", None, None, "complete", F(22, "Oven 1", 160, 0), None, None),
    (10, "બેચ તેવીસ, ઓવન બે, દોઢસો ડિગ્રી, શૂન્ય રિજેક્ટ", None, None, "complete", F(23, "Oven 2", 150, 0), None, None),
    (11, "બેચ સત્તર, ઓવન બે, એક સો સિત્તેર ડિગ્રી, સાત રિજેક્ટ", None, None, "complete", F(17, "Oven 2", 170, 7), None, None),
    (12, "આજે વરસાદ છે", None, None, "not_understood", F(None, None, None, None), None, None),
]
GU = {row[0]: row for row in GU_ROWS}


def run(n):
    _, text, draft, expect, *_ = GU[n]
    return post(text, draft=draft, expect=expect)


@pytest.mark.parametrize("row", GU_ROWS, ids=[f"row{r[0]}" for r in GU_ROWS])
def test_gujarati_table_row(row):
    _, text, draft, expect, status, fields, ask, suggest = row
    body = post(text, draft=draft, expect=expect)
    assert body["status"] == status
    assert body["fields"] == fields
    assert body["ask"] == ask
    assert (body["suggest"] or {}).get("value") == suggest
    assert body["hint"] is None


@pytest.mark.parametrize("n, temp_flag, rejects_flag", [
    (1, False, False), (4, True, False), (9, True, False), (10, True, False), (11, False, True),
])
def test_gujarati_flags(n, temp_flag, rejects_flag):
    assert run(n)["flags"] == {"temp_out_of_limit": temp_flag, "rejects_over_limit": rejects_flag}


def test_gujarati_row7_problem_is_the_impossible_temperature():
    assert run(7)["problems"] == [{"field": "temperature_c", "value": 900, "reason": "impossible"}]


def test_gujarati_row8_unknown_machine():
    body = run(8)
    assert body["problems"] == [{"field": "machine", "value": "oven 3", "reason": "unknown_machine"}]
    assert body["suggest"] == {"field": "machine", "value": "Oven 2"}


# The prompts of the research file (A2.5): `text` is spoken, `roman` is shown.
@pytest.mark.parametrize("n, text, roman", [
    (1, "બેચ 14, ઓવન 2, 180 ડિગ્રી, 3 રિજેક્ટ. બરાબર છે?", "Batch 14, Oven 2, 180 degree, 3 reject. Barabar chhe?"),
    (5, "ટેમ્પરેચર કેટલું હતું?", "Temperature ketlu hatu?"),
    (8, "ઓવન 2 બોલ્યા? હા કે ના?", "Oven 2 bolya? Ha ke na?"),
    (12, "સમજાયું નહીં, ફરીથી બોલો", "Samjayu nahi, farithi bolo"),
], ids=["readback", "ask_temperature", "confirm_machine", "not_understood"])
def test_gujarati_say(n, text, roman):
    assert run(n)["say"] == {"hi": text, "roman": roman, "text": text, "lang": "gu-IN"}


@pytest.mark.parametrize("utterance, text, roman", [
    ("ઓવન બે, એક સો એંસી ડિગ્રી, ત્રણ રિજેક્ટ", "બેચ નંબર શું છે?", "Batch number shu chhe?"),
    ("બેચ 5, 180 ડિગ્રી, 3 રિજેક્ટ", "કયું મશીન? ઓવન 1 કે ઓવન 2?", "Kayu machine? Oven 1 ke Oven 2?"),
    ("બેચ 5, ઓવન 1, 180 ડિગ્રી", "કેટલા રિજેક્ટ થયા?", "Ketla reject thaya?"),
    ("", "અવાજ ન આવ્યો, ફરીથી બોલો", "Avaj na aavyo, farithi bolo"),
], ids=["ask_batch", "ask_machine", "ask_rejects", "no_speech"])
def test_gujarati_questions(utterance, text, roman):
    say = post(utterance)["say"]
    assert (say["text"], say["roman"]) == (text, roman)


@pytest.mark.parametrize("text, answer", [
    ("હા", "yes"), ("બરાબર છે", "yes"), ("સાચું", "yes"), ("yes", "yes"),
    ("ના", "no"), ("નથી", "no"), ("બરાબર નથી", "no"), ("ખોટું", "no"),
    ("શું", "unclear"), ("", "unclear"),
    ("ખબર નથી", "unclear"), ("મને ખબર નથી", "unclear"), ("ના, ખબર નથી", "unclear"),  # "I don't know" is not a no
])
def test_gujarati_confirm(text, answer):
    r = client.post("/api/confirm", json={"text": text, "lang": "gu"})
    assert r.status_code == 200 and r.json() == {"answer": answer}


@pytest.mark.parametrize("text, fields", [
    ("batch 14 oven 2 180 degree 3 reject", F(14, "Oven 2", 180, 3)),
    ("batch seventeen oven two one eighty five degree seven rejects", F(17, "Oven 2", 185, 7)),
    ("oven 1 batch number twenty temperature 175 reject nil", F(20, "Oven 1", 175, 0)),
])
def test_english_and_digits_read_the_same_in_gujarati(text, fields):
    hi, gu = post(text, lang="hi"), post(text, lang="gu")
    assert hi["fields"] == gu["fields"] == fields
    assert hi["status"] == gu["status"] == "complete"


@pytest.mark.parametrize("text, temp", [("દોઢસો ડિગ્રી", 150), ("અઢીસો ડિગ્રી", 250), ("સો ડિગ્રી", 100)])
def test_gujarati_colloquial_numbers(text, temp):
    assert post(text)["fields"]["temperature_c"] == temp


def test_gujarati_digits_and_thousand():
    assert post("બેચ ૧૪ ઓવન ૨ ૧૮૦ ડિગ્રી ૩ રિજેક્ટ")["fields"] == F(14, "Oven 2", 180, 3)
    assert post("બેચ બે હજાર પાંચ સો")["fields"]["batch_no"] == 2500


def test_sattar_is_17_in_gujarati_and_70_in_hindi():
    # The research's reason for never guessing the language: one sound, two numbers.
    assert post("બેચ સત્તર", lang="gu")["fields"]["batch_no"] == 17
    assert post("बैच सत्तर", lang="hi")["fields"]["batch_no"] == 70
    assert post("बैच सत्तर", lang="mr")["fields"]["batch_no"] == 70


@pytest.mark.parametrize("text, lang", [
    ("बैच चौदह, ओवन दो", "gu"),                         # Devanagari on a Gujarati station
    ("பேட்ச் பதினான்கு, ஓவன் இரண்டு", "gu"),          # Tamil on a Gujarati station
    ("બેચ ચૌદ, ઓવન બે, એક સો એંસી ડિગ્રી", "hi"),       # Gujarati on a Hindi station
    ("batch 14 ઓવન 2 180 degree 3 reject", "mr"),       # one Gujarati word among English
])
def test_other_script_is_refused_with_a_hint(text, lang):
    body = post(text, lang=lang)
    assert (body["status"], body["hint"]) == ("not_understood", "wrong_language")
    assert body["fields"] == F(None, None, None, None) and body["flags"] == NO_FLAGS


def test_wrong_language_prompt():
    assert post("बैच चौदह")["say"] == {
        "hi": "ભાષા જુદી લાગે છે. ઉપર તમારી ભાષા પસંદ કરો", "roman": "Bhasha judi lage chhe. Upar tamari bhasha pasand karo",
        "text": "ભાષા જુદી લાગે છે. ઉપર તમારી ભાષા પસંદ કરો", "lang": "gu-IN"}


def test_gujarati_samples_have_no_recording_and_parse():
    entry = next(l for l in client.get("/api/config").json()["languages"] if l["code"] == "gu")
    samples = {s["id"]: s for s in entry["samples"]}
    assert set(samples) == {"gu1", "gu2"} and all(s["audio_url"] is None and s["lang"] == "gu" for s in samples.values())
    one, two = post(samples["gu1"]["text"]), post(samples["gu2"]["text"])
    assert (one["status"], one["fields"]) == ("complete", F(14, "Oven 2", 180, 3))
    assert (two["status"], two["fields"]) == ("complete", F(15, "Oven 1", 210, 2))


# ---------- the generated number table ----------
def table():
    return json.loads((ROOT / "server" / "domain" / "lang" / "numbers_gu.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("phrase, value", [
    ("શૂન્ય", 0), ("ચૌદ", 14), ("સત્તર", 17), ("સિત્તેર", 70), ("એક સો", 100), ("એક સો પંચોતેર", 175),
    ("એક સો એંસી", 180), ("બે સો દસ", 210), ("નવ સો", 900), ("નવ સો નવાણું", 999),
])
def test_spot_value(phrase, value):
    assert table()[phrase] == value


def test_table_is_complete_and_clean():
    t = table()
    assert len(t) == 1000 and sorted(t.values()) == list(range(1000))
    assert [p for p in t if not p or p != p.strip() or set("<>[]=%|") & set(p)] == []


def test_committed_table_is_what_the_generator_writes(tmp_path, monkeypatch):
    # Through main(), so the rule sets it picks for Gujarati by default are the ones tested.
    monkeypatch.setattr(gen_numbers, "OUT", tmp_path)
    monkeypatch.setattr(gen_numbers, "ROOT", tmp_path)  # only for the printed path; CLDR stays the vendored folder
    gen_numbers.main(["gu"])
    assert (tmp_path / "numbers_gu.json").read_bytes() == (ROOT / "server" / "domain" / "lang" / "numbers_gu.json").read_bytes()


def test_vendored_cldr_file_matches_the_recorded_hash():
    digest = hashlib.sha256((CLDR / "gu.xml").read_bytes()).hexdigest()
    assert f"{digest}  gu.xml" in (CLDR / "README").read_text(encoding="utf-8")


def test_table_matches_an_independent_expansion():
    # Not the generator: the words for 0 to 99 are read straight off the plain rule lines of the
    # CLDR file ("14: ચૌદ;"), and hundreds are built by hand from the one rule CLDR 49 has for them,
    # `100: << સો[ >>];`, that is "<head> સો" plus " <rest>" when the rest is not zero.
    rules = (CLDR / "gu.xml").read_text(encoding="utf-8").split("%spellout-cardinal:")[1].split("%spellout-ordinal")[0]
    below_100 = {int(n): w for n, w in re.findall(r"^\s*(\d+): ([^;<>=\[%]+);$", rules, re.M)}
    assert sorted(below_100) == list(range(100))
    expected = {n: below_100[n] if n < 100 else f"{below_100[n // 100]} સો" + (f" {below_100[n % 100]}" if n % 100 else "")
                for n in range(1000)}
    assert {v: p for p, v in table().items()} == expected


def test_parser_reads_every_table_phrase_split_or_joined():
    wrong = []
    for phrase, n in table().items():
        for text in (f"{phrase} રિજેક્ટ", f"{phrase.replace(' ', '')} રિજેક્ટ", f"રિજેક્ટ {phrase}."):
            if parser.parse(text, config.STATION, lang="gu")["fields"]["rejects"] != n:
                wrong.append((text, n))
    assert wrong == []


def test_a_swapped_number_word_changes_the_reading(monkeypatch):
    # The table rows above depend on each word's value: with સત્તર (17) and સિત્તેર (70) swapped,
    # row 11 reads batch 70 and 117 degrees, so its row test fails. The pack-level mutation check,
    # kept in the suite.
    pack = config.LANGS["gu"]
    swapped = dict(pack["numbers"]["table"], **{"સત્તર": 70, "સિત્તેર": 17, "એક સો સિત્તેર": 117})
    monkeypatch.setitem(parser.PACKS, "gu", parser._compile(dict(pack, numbers=dict(pack["numbers"], table=swapped))))
    body = post(GU[11][1])
    assert body["fields"] == F(70, "Oven 2", 117, 7) != GU[11][5]
