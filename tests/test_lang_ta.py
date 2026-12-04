"""Tamil language pack (beta): the test table and confirm cases of the language research (A4),
through `/api/parse` and `/api/confirm` with `lang: "ta"`, and its generated number table.

Expected values are typed from the research table, never computed by the parser. The sentences were
written without a native speaker; the pack is marked beta for that reason. Spoken Tamil numbers
differ most from the written ones, so row 10 (spoken forms) passes only through the pack's
hand-written colloquial list.
"""
import hashlib
import json
import re
import unicodedata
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


def post(text, lang="ta", draft=None, expect=None):
    r = client.post("/api/parse", json={"station_id": "oven-line", "text": text, "draft": draft,
                                        "expect": expect, "lang": lang})
    assert r.status_code == 200, r.text
    return r.json()


# (row, utterance, draft, expect, status, fields, ask, suggested machine)
TA_ROWS = [
    (1, "பேட்ச் பதினான்கு, ஓவன் இரண்டு, நூற்று எண்பது டிகிரி, மூன்று ரிஜெக்ட்", None, None, "complete", F(14, "Oven 2", 180, 3), None, None),
    (2, "பேட்ச் 14 ஓவன் 2 180 டிகிரி 3 ரிஜெக்ட்", None, None, "complete", F(14, "Oven 2", 180, 3), None, None),
    (3, "batch 14 ஓவன் 2 180 degree 3 reject", None, None, "complete", F(14, "Oven 2", 180, 3), None, None),
    (4, "batch fifteen, oven ஒன்று, இருநூற்று பத்து degree, இரண்டு reject", None, None, "complete", F(15, "Oven 1", 210, 2), None, None),
    (5, "பேட்ச் பதினாறு, ஓவன் இரண்டு, நான்கு ரிஜெக்ட்", None, None, "need_field", F(16, "Oven 2", None, 4), "temperature_c", None),
    (6, "நூற்று எழுபத்து ஐந்து", F(16, "Oven 2", None, 4), "temperature_c", "complete", F(16, "Oven 2", 175, 4), None, None),
    (7, "பேட்ச் இருபது, ஓவன் ஒன்று, தொள்ளாயிரம் டிகிரி, இரண்டு ரிஜெக்ட்", None, None, "need_field", F(20, "Oven 1", None, 2), "temperature_c", None),
    (8, "பேட்ச் பதினெட்டு, ஓவன் மூன்று, நூற்று எண்பது டிகிரி, ஒரு ரிஜெக்ட்", None, None, "confirm_machine", F(18, None, 180, 1), None, "Oven 2"),
    (9, "பேட்ச் இருபத்திரண்டு, ஓவன் ஒன்று, நூற்று அறுபது டிகிரி, ரிஜெக்ட் இல்லை", None, None, "complete", F(22, "Oven 1", 160, 0), None, None),
    (10, "பேட்ச் அஞ்சு, ஓவன் ரெண்டு, நூத்தி எம்பது டிகிரி, மூணு ரிஜெக்ட்", None, None, "complete", F(5, "Oven 2", 180, 3), None, None),
    (11, "பேட்ச் 24 ஓவன் 2 182 டிகிரி 6 ரிஜெக்ட்", None, None, "complete", F(24, "Oven 2", 182, 6), None, None),
    (12, "இன்று மழை பெய்கிறது", None, None, "not_understood", F(None, None, None, None), None, None),
]
TA = {row[0]: row for row in TA_ROWS}


def run(n):
    _, text, draft, expect, *_ = TA[n]
    return post(text, draft=draft, expect=expect)


@pytest.mark.parametrize("row", TA_ROWS, ids=[f"row{r[0]}" for r in TA_ROWS])
def test_tamil_table_row(row):
    _, text, draft, expect, status, fields, ask, suggest = row
    body = post(text, draft=draft, expect=expect)
    assert body["status"] == status
    assert body["fields"] == fields
    assert body["ask"] == ask
    assert (body["suggest"] or {}).get("value") == suggest
    assert body["hint"] is None


@pytest.mark.parametrize("n, temp_flag, rejects_flag", [
    (1, False, False), (4, True, False), (9, True, False), (10, False, False), (11, False, True),
])
def test_tamil_flags(n, temp_flag, rejects_flag):
    assert run(n)["flags"] == {"temp_out_of_limit": temp_flag, "rejects_over_limit": rejects_flag}


def test_tamil_row7_problem_is_the_impossible_temperature():
    assert run(7)["problems"] == [{"field": "temperature_c", "value": 900, "reason": "impossible"}]


def test_tamil_row8_unknown_machine():
    body = run(8)
    assert body["problems"] == [{"field": "machine", "value": "oven 3", "reason": "unknown_machine"}]
    assert body["suggest"] == {"field": "machine", "value": "Oven 2"}


# The prompts of the research file (A2.5): `text` is spoken, `roman` is shown.
@pytest.mark.parametrize("n, text, roman", [
    (1, "பேட்ச் 14, ஓவன் 2, 180 டிகிரி, 3 ரிஜெக்ட். சரியா?", "Batch 14, Oven 2, 180 degree, 3 reject. Sariya?"),
    (5, "டெம்பரேச்சர் எவ்வளவு?", "Temperature evvalavu?"),
    (8, "ஓவன் 2 என்று சொன்னீர்களா? ஆமா அல்லது இல்லை?", "Oven 2 endru sonneergala? Aama alladhu illai?"),
    (12, "புரியவில்லை, மறுபடியும் சொல்லுங்கள்", "Puriyavillai, marupadiyum sollungal"),
], ids=["readback", "ask_temperature", "confirm_machine", "not_understood"])
def test_tamil_say(n, text, roman):
    assert run(n)["say"] == {"hi": text, "roman": roman, "text": text, "lang": "ta-IN"}


@pytest.mark.parametrize("utterance, text, roman", [
    ("ஓவன் இரண்டு, நூற்று எண்பது டிகிரி, மூன்று ரிஜெக்ட்", "பேட்ச் நம்பர் என்ன?", "Batch number enna?"),
    ("பேட்ச் 5, 180 டிகிரி, 3 ரிஜெக்ட்", "எந்த மெஷின்? ஓவன் 1 அல்லது ஓவன் 2?", "Endha machine? Oven 1 alladhu Oven 2?"),
    ("பேட்ச் 5, ஓவன் 1, 180 டிகிரி", "எத்தனை ரிஜெக்ட்?", "Ethanai reject?"),
    ("", "சத்தம் கேட்கவில்லை, மறுபடியும் சொல்லுங்கள்", "Saththam ketkavillai, marupadiyum sollungal"),
], ids=["ask_batch", "ask_machine", "ask_rejects", "no_speech"])
def test_tamil_questions(utterance, text, roman):
    say = post(utterance)["say"]
    assert (say["text"], say["roman"]) == (text, roman)


@pytest.mark.parametrize("text, answer", [
    ("ஆமா", "yes"), ("ஆமாம்", "yes"), ("சரி", "yes"), ("yes", "yes"),
    ("இல்லை", "no"), ("சரி இல்லை", "no"), ("வேண்டாம்", "no"), ("தப்பு", "no"),  # சரி இல்லை: the no-word wins
    ("என்ன", "unclear"), ("", "unclear"), ("எனக்கு தெரியாது", "unclear"),
])
def test_tamil_confirm(text, answer):
    r = client.post("/api/confirm", json={"text": text, "lang": "ta"})
    assert r.status_code == 200 and r.json() == {"answer": answer}


@pytest.mark.parametrize("text, fields", [
    ("batch 14 oven 2 180 degree 3 reject", F(14, "Oven 2", 180, 3)),
    ("batch seventeen oven two one eighty five degree seven rejects", F(17, "Oven 2", 185, 7)),
    ("oven 1 batch number twenty temperature 175 reject nil", F(20, "Oven 1", 175, 0)),
])
def test_english_and_digits_read_the_same_in_tamil(text, fields):
    hi, ta = post(text, lang="hi"), post(text, lang="ta")
    assert hi["fields"] == ta["fields"] == fields
    assert hi["status"] == ta["status"] == "complete"


# The spoken forms the research names (A2.3), hand-written in the pack and marked unconfirmed.
@pytest.mark.parametrize("text, rejects", [
    ("ஒண்ணு ரிஜெக்ட்", 1), ("ரெண்டு ரிஜெக்ட்", 2), ("மூணு ரிஜெக்ட்", 3), ("நாலு ரிஜெக்ட்", 4), ("அஞ்சு ரிஜெக்ட்", 5),
    ("ஒம்பது ரிஜெக்ட்", 9), ("அம்பது ரிஜெக்ட்", 50), ("எம்பது ரிஜெக்ட்", 80), ("நூத்தி எம்பது ரிஜெக்ட்", 180),
    ("நூற்றெண்பது ரிஜெக்ட்", 180), ("இருபத்திரண்டு ரிஜெக்ட்", 22), ("எண்ணூறு ரிஜெக்ட்", 800),
    ("பூஜ்ஜியம் ரிஜெக்ட்", 0), ("சைபர் ரிஜெக்ட்", 0),
])
def test_tamil_colloquial_numbers(text, rejects):
    assert post(text)["fields"]["rejects"] == rejects


def test_tamil_colloquial_list_is_unconfirmed():
    entries = config.LANGS["ta"]["numbers"]["colloquial"]
    assert len(entries) == 14 and all(e["confirmed_by"] is None for e in entries)


@pytest.mark.parametrize("text, value", [
    ("பேட்ச் ஒன்று", 1), ("பேட்ச் ஒரு", 1),                          # counting form and the form before a noun
    ("பேட்ச் பதினொன்று", 11), ("பேட்ச் பதினொரு", 11),
    ("பேட்ச் இருபத்து ஒன்று", 21), ("பேட்ச் இருபத்தொரு", 21),
    ("பேட்ச் நூற்றியொரு", 101), ("பேட்ச் நூற்று ஒன்று", 101),
])
def test_both_cldr_rule_sets_are_read(text, value):
    assert post(text)["fields"]["batch_no"] == value


def test_tamil_digits_thousand_and_split_compound():
    assert post("பேட்ச் ௧௪ ஓவன் ௨ ௧௮௦ டிகிரி ௩ ரிஜெக்ட்")["fields"] == F(14, "Oven 2", 180, 3)
    assert post("பேட்ச் ஆயிரம்")["fields"]["batch_no"] == 1000
    assert post("நூற்றுஎண்பது டிகிரி")["fields"]["temperature_c"] == 180      # the CLDR phrase written joined


def test_vowel_signs_in_either_encoding():
    # ொ can arrive as one code point (U+0BCA) or as ெ plus ா; both must read the same.
    composed = "பேட்ச் தொள்ளாயிரத்து ஒன்று"
    decomposed = unicodedata.normalize("NFD", composed)
    assert composed != decomposed
    assert post(composed)["fields"]["batch_no"] == post(decomposed)["fields"]["batch_no"] == 901


def test_tamil_machine_alias_avan():
    # அவன் is how a recogniser may write "oven" (research A2.2); unconfirmed, like the rest.
    assert post("அவன் இரண்டு")["fields"]["machine"] == "Oven 2"


@pytest.mark.parametrize("text, lang", [
    ("बैच चौदह, ओवन दो", "ta"),                           # Devanagari on a Tamil station
    ("બેચ ચૌદ, ઓવન બે", "ta"),                            # Gujarati on a Tamil station
    ("பேட்ச் பதினான்கு, ஓவன் இரண்டு", "hi"),               # Tamil on a Hindi station
    ("பேட்ச் பதினான்கு, ஓவன் இரண்டு", "gu"),               # Tamil on a Gujarati station
])
def test_other_script_is_refused_with_a_hint(text, lang):
    body = post(text, lang=lang)
    assert (body["status"], body["hint"]) == ("not_understood", "wrong_language")
    assert body["fields"] == F(None, None, None, None) and body["flags"] == NO_FLAGS


def test_wrong_language_prompt():
    text = "மொழி வேறாகத் தெரிகிறது. மேலே உங்கள் மொழியைத் தேர்ந்தெடுங்கள்"
    assert post("बैच चौदह")["say"] == {
        "hi": text, "roman": "Mozhi veraagath therigiradhu. Mele ungal mozhiyai thernthedungal", "text": text, "lang": "ta-IN"}


def test_tamil_samples_have_no_recording_and_parse():
    entry = next(l for l in client.get("/api/config").json()["languages"] if l["code"] == "ta")
    samples = {s["id"]: s for s in entry["samples"]}
    assert set(samples) == {"ta1", "ta2"} and all(s["audio_url"] is None and s["lang"] == "ta" for s in samples.values())
    one, two = post(samples["ta1"]["text"]), post(samples["ta2"]["text"])
    assert (one["status"], one["fields"]) == ("complete", F(14, "Oven 2", 180, 3))
    assert (two["status"], two["fields"]) == ("complete", F(15, "Oven 1", 210, 2))


# ---------- the generated number table ----------
def table():
    return json.loads((ROOT / "server" / "domain" / "lang" / "numbers_ta.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("phrase, value", [
    ("பூஜ்யம்", 0), ("ஒன்று", 1), ("ஒரு", 1), ("பதினான்கு", 14), ("பதினேழு", 17), ("எழுபது", 70), ("நூறு", 100),
    ("நூற்று எழுபத்து ஐந்து", 175), ("நூற்று எண்பது", 180), ("இருநூறு", 200), ("இருநூற்று பத்து", 210),
    ("எண்நூறு", 800), ("தொள்ளாயிரம்", 900),
])
def test_spot_value(phrase, value):
    assert table()[phrase] == value


def test_table_is_complete_and_clean():
    t = table()
    assert sorted(set(t.values())) == list(range(1000))
    assert 1000 < len(t) < 2000  # two rule sets merged: one or two phrases per value
    assert [p for p in t if not p or p != p.strip() or set("<>[]=%|") & set(p)] == []


def test_committed_table_is_what_the_generator_writes(tmp_path, monkeypatch):
    # Through main(), so the two rule sets it merges for Tamil by default are the ones tested.
    monkeypatch.setattr(gen_numbers, "OUT", tmp_path)
    monkeypatch.setattr(gen_numbers, "ROOT", tmp_path)  # only for the printed path; CLDR stays the vendored folder
    gen_numbers.main(["ta"])
    assert (tmp_path / "numbers_ta.json").read_bytes() == (ROOT / "server" / "domain" / "lang" / "numbers_ta.json").read_bytes()


def test_vendored_cldr_file_matches_the_recorded_hash():
    digest = hashlib.sha256((CLDR / "ta.xml").read_bytes()).hexdigest()
    assert f"{digest}  ta.xml" in (CLDR / "README").read_text(encoding="utf-8")


def _plain_words(rules, set_name):
    """The words for 0 to 19 of one rule set, read off its plain rule lines ("14: பதினான்கு;")."""
    body = rules.split(f"\n%{set_name}:\n")[1].split("\n%")[0]
    words = {int(n): w for n, w in re.findall(r"^(\d+): ([^;<>=\[%]+);$", body, re.M) if int(n) < 20}
    assert sorted(words) == list(range(20))
    return words


def test_table_matches_an_independent_expansion():
    # Not the generator: base words for 0 to 19 are read off the plain rule lines, and the compound
    # rules of CLDR 49 ta.xml are written out by hand here. Counting forms (%spellout-numbering):
    # "இருபத[்து >>|ு]", "நூற[்று >>|ு]", "தொள்ளாயிர[த்து >>|ம்]". Forms before a noun
    # (%spellout-cardinal): the same stems, but 1 joins as "ொரு" after tens and 900 and as "ியொரு"
    # after the other hundreds, and the rest follows "ு ".
    rules = (CLDR / "ta.xml").read_text(encoding="utf-8")
    counting, before_noun = _plain_words(rules, "spellout-numbering"), _plain_words(rules, "spellout-cardinal")
    tens = {2: "இருபத", 3: "முப்பத", 4: "நாற்பத", 5: "ஐம்பத", 6: "அறுபத", 7: "எழுபத", 8: "எண்பத", 9: "தொண்ணூற"}
    hundreds = {1: "நூற", 2: "இருநூற", 3: "முந்நூற", 4: "நானூற", 5: "ஐநூற", 6: "அறுநூற", 7: "எழுநூற", 8: "எண்நூற"}

    def numbering(n):
        if n < 20:
            return counting[n]
        if n < 100:
            stem, r = tens[n // 10], n % 10
            return stem + ("ு" if not r else ("்று " if n >= 90 else "்து ") + numbering(r))
        r = n % 100
        if n >= 900:
            return "தொள்ளாயிர" + ("ம்" if not r else "த்து " + numbering(r))
        return hundreds[n // 100] + ("ு" if not r else "்று " + numbering(r))

    def cardinal(n):
        if n < 20:
            return before_noun[n]
        if n < 100:
            stem, r = tens[n // 10], n % 10
            link = "்ற" if n >= 90 else "்த"
            return stem + ("ு" if not r else link + ("ொரு" if r == 1 else "ு " + cardinal(r)))
        r = n % 100
        if n >= 900:
            return "தொள்ளாயிர" + ("ம்" if not r else "த்த" + ("ொரு" if r == 1 else "ு " + cardinal(r)))
        return hundreds[n // 100] + ("ு" if not r else "்ற" + ("ியொரு" if r == 1 else "ு " + cardinal(r)))

    expected = {n: {numbering(n), cardinal(n)} for n in range(1000)}
    got = {}
    for phrase, n in table().items():
        got.setdefault(n, set()).add(phrase)
    assert got == expected
    assert sum(len(p) for p in expected.values()) == len(table())


def test_parser_reads_every_table_phrase_split_or_joined():
    wrong = []
    for phrase, n in table().items():
        for text in (f"{phrase} ரிஜெக்ட்", f"{phrase.replace(' ', '')} ரிஜெக்ட்", f"ரிஜெக்ட் {phrase}."):
            if parser.parse(text, config.STATION, lang="ta")["fields"]["rejects"] != n:
                wrong.append((text, n))
    assert wrong == []


def test_a_swapped_number_word_changes_the_reading(monkeypatch):
    # The table rows above depend on each word's value: with பதினான்கு (14) and பதினாறு (16)
    # swapped, row 1 reads batch 16, so its row test fails. The pack-level mutation check, kept
    # in the suite.
    pack = config.LANGS["ta"]
    swapped = dict(pack["numbers"]["table"], **{"பதினான்கு": 16, "பதினாறு": 14})
    monkeypatch.setitem(parser.PACKS, "ta", parser._compile(dict(pack, numbers=dict(pack["numbers"], table=swapped))))
    body = post(TA[1][1])
    assert body["fields"] == F(16, "Oven 2", 180, 3) != TA[1][5]
