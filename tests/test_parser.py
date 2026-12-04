"""Parser tests: PRD 4.6 table, 4.4 confirm cases, 4.2 number words, 4.7/4.8 texts, 3.5 samples.

Expected values are typed from the PRD, never computed by the parser.
"""
import pytest
from fastapi.testclient import TestClient

from server import config
from server.domain import parser
from server.main import app

client = TestClient(app)


def F(b, m, t, r):
    return {"batch_no": b, "machine": m, "temperature_c": t, "rejects": r}


def post_parse(text, draft=None, expect=None, station_id="oven-line"):
    r = client.post("/api/parse", json={"station_id": station_id, "text": text, "draft": draft, "expect": expect})
    assert r.status_code == 200, r.text
    return r.json()


# PRD 4.6: (row, utterance, draft, expect, status, fields, ask, suggested machine)
TABLE = [
    (1, "Batch chaudah, oven do, ek sau assi degree, teen reject", None, None, "complete", F(14, "Oven 2", 180, 3), None, None),
    (2, "बैच चौदह ओवन दो एक सौ अस्सी डिग्री तीन रिजेक्ट", None, None, "complete", F(14, "Oven 2", 180, 3), None, None),
    (3, "बैच 14 ओवन 2 180 डिग्री 3 रिजेक्ट", None, None, "complete", F(14, "Oven 2", 180, 3), None, None),
    (4, "batch fourteen, oven do, 180 degree, teen reject", None, None, "complete", F(14, "Oven 2", 180, 3), None, None),
    (5, "batch seventeen oven two one eighty five degree saat reject", None, None, "complete", F(17, "Oven 2", 185, 7), None, None),
    (6, "Batch pandrah, oven ek, do sau das degree, do reject", None, None, "complete", F(15, "Oven 1", 210, 2), None, None),
    (7, "oven ek batch number bees temperature ek sau pachattar reject paanch", None, None, "complete", F(20, "Oven 1", 175, 5), None, None),
    (8, "Batch solah, oven do, chaar reject", None, None, "need_field", F(16, "Oven 2", None, 4), "temperature_c", None),
    (9, "ek sau pachattar", F(16, "Oven 2", None, 4), "temperature_c", "complete", F(16, "Oven 2", 175, 4), None, None),
    (10, "Batch athaarah, oven teen, ek sau assi degree, ek reject", None, None, "confirm_machine", F(18, None, 180, 1), None, "Oven 2"),
    (11, "batch unnis open do ek sau nabbe degree do reject", None, None, "confirm_machine", F(19, None, 190, 2), None, "Oven 2"),
    (12, "Batch bees, oven ek, nau sau degree, do reject", None, None, "need_field", F(20, "Oven 1", None, 2), "temperature_c", None),
    (13, "batch ikkis oven do ek sau assi degree do hazaar reject", None, None, "need_field", F(21, "Oven 2", 180, None), "rejects", None),
    (14, "batch bais oven ek ek sau saath degree koi reject nahi", None, None, "complete", F(22, "Oven 1", 160, 0), None, None),
    (15, "batch teis oven do dedh sau degree zero reject", None, None, "complete", F(23, "Oven 2", 150, 0), None, None),
    (16, "batch 24 oven 2 one hundred and eighty two degrees 6 rejects", None, None, "complete", F(24, "Oven 2", 182, 6), None, None),
    (17, "batch pachchis oven do ek sau assi teen reject", None, None, "complete", F(25, "Oven 2", 180, 3), None, None),
    (18, "oven do, ek sau assi degree, teen reject", None, None, "need_field", F(None, "Oven 2", 180, 3), "batch_no", None),
    (19, "aaj mausam achha hai", None, None, "not_understood", F(None, None, None, None), None, None),
    (20, "", None, None, "no_speech", F(None, None, None, None), None, None),
    (21, "", F(18, "Oven 2", 180, 1), None, "complete", F(18, "Oven 2", 180, 1), None, None),
    (22, "do", F(18, None, 180, 1), "machine", "complete", F(18, "Oven 2", 180, 1), None, None),
    (23, "batch chhabbis oven ek 175° 2 reject", None, None, "complete", F(26, "Oven 1", 175, 2), None, None),
]
ROW = {row[0]: row for row in TABLE}


def run_row(n):
    _, text, draft, expect, *_ = ROW[n]
    return post_parse(text, draft, expect)


@pytest.mark.parametrize("row", TABLE, ids=[f"row{r[0]}" for r in TABLE])
def test_table_row(row):
    _, text, draft, expect, status, fields, ask, suggest = row
    body = post_parse(text, draft, expect)
    assert body["status"] == status
    assert body["fields"] == fields
    assert body["ask"] == ask
    assert (body["suggest"] or {}).get("value") == suggest


def test_row12_problem_is_exactly_the_impossible_temperature():
    assert run_row(12)["problems"] == [{"field": "temperature_c", "value": 900, "reason": "impossible"}]


def test_row13_problem_is_the_impossible_rejects():
    assert run_row(13)["problems"] == [{"field": "rejects", "value": 2000, "reason": "impossible"}]


def test_row10_unknown_machine_problem_and_suggest():
    body = run_row(10)
    assert body["problems"] == [{"field": "machine", "value": "oven 3", "reason": "unknown_machine"}]
    assert body["suggest"] == {"field": "machine", "value": "Oven 2"}


def test_row11_uncertain_word_suggests_without_problem():
    assert run_row(11)["problems"] == []


@pytest.mark.parametrize("n, temp_flag, rejects_flag", [
    (1, False, False), (6, True, False), (14, True, False), (15, True, False), (16, False, True),
])
def test_flags(n, temp_flag, rejects_flag):
    assert run_row(n)["flags"] == {"temp_out_of_limit": temp_flag, "rejects_over_limit": rejects_flag}


# PRD 4.7 and 4.8, typed from the PRD text.
@pytest.mark.parametrize("text, draft, expect, hi, roman", [
    (ROW[1][1], None, None, "बैच 14, ओवन 2, 180 डिग्री, 3 रिजेक्ट। सही है?", "Batch 14, Oven 2, 180 degree, 3 reject. Sahi hai?"),
    (ROW[8][1], None, None, "टेम्परेचर कितना था?", "Temperature kitna tha?"),
    (ROW[18][1], None, None, "बैच नंबर क्या है?", "Batch number kya hai?"),
    ("batch 5 180 degree 3 reject", None, None, "कौन सी मशीन? ओवन 1 या ओवन 2?", "Kaun si machine? Oven 1 ya Oven 2?"),
    (ROW[13][1], None, None, "कितने रिजेक्ट हुए?", "Kitne reject hue?"),
    (ROW[10][1], None, None, "ओवन 2 बोला? हाँ या नहीं?", "Oven 2 bola? Haan ya nahi?"),
    (ROW[19][1], None, None, "समझ नहीं आया, फिर से बोलिए", "Samajh nahi aaya, phir se boliye"),
    ("", None, None, "आवाज़ नहीं आई, फिर से बोलिए", "Awaaz nahi aayi, phir se boliye"),
], ids=["readback", "ask_temperature", "ask_batch", "ask_machine", "ask_rejects", "confirm_machine",
        "not_understood", "no_speech"])
def test_say(text, draft, expect, hi, roman):
    assert post_parse(text, draft, expect)["say"] == {"hi": hi, "roman": roman}


# PRD 4.4
@pytest.mark.parametrize("text, answer", [
    ("haan", "yes"), ("हाँ", "yes"), ("ji haan sahi hai", "yes"), ("yes", "yes"), ("theek hai", "yes"),
    ("nahi", "no"), ("नहीं", "no"), ("no", "no"), ("sahi nahi hai", "no"), ("galat", "no"),
    ("kya", "unclear"), ("", "unclear"),
])
def test_confirm(text, answer):
    r = client.post("/api/confirm", json={"text": text})
    assert r.status_code == 200 and r.json() == {"answer": answer}


# Audit PARSE-1: a final "na" after a yes is a tag ("haan na" = "yes, of course"), not a no.
@pytest.mark.parametrize("text, answer", [
    ("haan na", "yes"), ("sahi hai na", "yes"), ("theek hai na", "yes"), ("हाँ ना", "yes"), ("ठीक है ना।", "yes"),
    ("na", "no"), ("nahi na", "no"), ("ना", "no"),
    ("haan nahi na", "no"),   # another no-word before the tag still wins
    ("na haan", "no"),        # only a final "na" is a tag
    ("haan, na", "no"),       # a pause before it makes "na" an answer of its own
    ("kya na", "no"),         # no yes-word before it: still a no
])
def test_confirm_tag_na(text, answer):
    assert parser.confirm(text, "hi") == answer


# PRD 4.2, every roman and Devanagari word, extracted from the PRD table.
NUMBER_WORDS = [
    ("shunya", 0), ("zero", 0), ("शून्य", 0), ("ज़ीरो", 0), ("pachchis", 25), ("पच्चीस", 25),
    ("pachas", 50), ("पचास", 50), ("pachhattar", 75), ("पचहत्तर", 75), ("ek", 1), ("एक", 1),
    ("chhabbis", 26), ("छब्बीस", 26), ("ikyavan", 51), ("इक्यावन", 51), ("chhihattar", 76),
    ("छिहत्तर", 76), ("do", 2), ("दो", 2), ("sattais", 27), ("सत्ताईस", 27), ("bavan", 52),
    ("बावन", 52), ("satahattar", 77), ("सतहत्तर", 77), ("teen", 3), ("तीन", 3), ("atthais", 28),
    ("अट्ठाईस", 28), ("tirpan", 53), ("तिरपन", 53), ("athahattar", 78), ("अठहत्तर", 78),
    ("chaar", 4), ("चार", 4), ("untis", 29), ("उनतीस", 29), ("chauvan", 54), ("चौवन", 54),
    ("unasi", 79), ("उनासी", 79), ("paanch", 5), ("पांच", 5), ("tees", 30), ("तीस", 30),
    ("pachpan", 55), ("पचपन", 55), ("assi", 80), ("अस्सी", 80), ("chhah", 6), ("chhe", 6),
    ("छह", 6), ("छः", 6), ("ikattis", 31), ("इकतीस", 31), ("chhappan", 56), ("छप्पन", 56),
    ("ikyasi", 81), ("इक्यासी", 81), ("saat", 7), ("सात", 7), ("battis", 32), ("बत्तीस", 32),
    ("sattavan", 57), ("सत्तावन", 57), ("bayasi", 82), ("बयासी", 82), ("aath", 8), ("आठ", 8),
    ("taintis", 33), ("तैंतीस", 33), ("atthavan", 58), ("अट्ठावन", 58), ("tirasi", 83),
    ("तिरासी", 83), ("nau", 9), ("नौ", 9), ("chauntis", 34), ("चौंतीस", 34), ("unsath", 59),
    ("उनसठ", 59), ("chaurasi", 84), ("चौरासी", 84), ("das", 10), ("दस", 10), ("paintis", 35),
    ("पैंतीस", 35), ("saath", 60), ("साठ", 60), ("pachasi", 85), ("पचासी", 85), ("gyarah", 11),
    ("ग्यारह", 11), ("chhattis", 36), ("छत्तीस", 36), ("iksath", 61), ("इकसठ", 61),
    ("chhiyasi", 86), ("छियासी", 86), ("barah", 12), ("बारह", 12), ("saintis", 37), ("सैंतीस", 37),
    ("basath", 62), ("बासठ", 62), ("sattasi", 87), ("सत्तासी", 87), ("terah", 13), ("तेरह", 13),
    ("adtis", 38), ("अड़तीस", 38), ("tirsath", 63), ("तिरसठ", 63), ("atthasi", 88),
    ("अट्ठासी", 88), ("chaudah", 14), ("चौदह", 14), ("untalis", 39), ("उनतालीस", 39),
    ("chaunsath", 64), ("चौंसठ", 64), ("navasi", 89), ("नवासी", 89), ("pandrah", 15),
    ("पंद्रह", 15), ("chalis", 40), ("चालीस", 40), ("painsath", 65), ("पैंसठ", 65), ("nabbe", 90),
    ("नब्बे", 90), ("solah", 16), ("सोलह", 16), ("iktalis", 41), ("इकतालीस", 41),
    ("chhiyasath", 66), ("छियासठ", 66), ("ikyanve", 91), ("इक्यानवे", 91), ("satrah", 17),
    ("सत्रह", 17), ("bayalis", 42), ("बयालीस", 42), ("sadsath", 67), ("सड़सठ", 67), ("banve", 92),
    ("बानवे", 92), ("atharah", 18), ("अठारह", 18), ("taintalis", 43), ("तैंतालीस", 43),
    ("adsath", 68), ("अड़सठ", 68), ("tiranve", 93), ("तिरानवे", 93), ("unnis", 19), ("उन्नीस", 19),
    ("chavalis", 44), ("चवालीस", 44), ("unhattar", 69), ("उनहत्तर", 69), ("chauranve", 94),
    ("चौरानवे", 94), ("bees", 20), ("बीस", 20), ("paintalis", 45), ("पैंतालीस", 45),
    ("sattar", 70), ("सत्तर", 70), ("panchanve", 95), ("पंचानवे", 95), ("ikkis", 21),
    ("इक्कीस", 21), ("chhiyalis", 46), ("छियालीस", 46), ("ikhattar", 71), ("इकहत्तर", 71),
    ("chhiyanve", 96), ("छियानवे", 96), ("bais", 22), ("बाईस", 22), ("saintalis", 47),
    ("सैंतालीस", 47), ("bahattar", 72), ("बहत्तर", 72), ("sattanve", 97), ("सत्तानवे", 97),
    ("teis", 23), ("तेईस", 23), ("adtalis", 48), ("अड़तालीस", 48), ("tihattar", 73),
    ("तिहत्तर", 73), ("atthanve", 98), ("अट्ठानवे", 98), ("chaubis", 24), ("चौबीस", 24),
    ("unchas", 49), ("उनचास", 49), ("chauhattar", 74), ("चौहत्तर", 74), ("ninyanve", 99),
    ("निन्यानवे", 99),
]


def test_number_word_count():
    assert len(NUMBER_WORDS) >= 200 and {n for _, n in NUMBER_WORDS} == set(range(100))


@pytest.mark.parametrize("word, n", NUMBER_WORDS)
def test_number_word(word, n):
    body = parser.parse(f"{word} reject", config.STATION, config.PROMPTS)
    assert body["fields"]["rejects"] == n


# PRD 3.5: the stored samples, read from server/domain/samples.json, through the endpoint.
def test_samples():
    sample = {s["id"]: s["text"] for s in config.SAMPLES}
    s1 = post_parse(sample["s1"])
    assert (s1["status"], s1["fields"], s1["flags"]) == (
        "complete", F(14, "Oven 2", 180, 3), {"temp_out_of_limit": False, "rejects_over_limit": False})
    s2 = post_parse(sample["s2"])
    assert (s2["status"], s2["fields"], s2["flags"]) == (
        "complete", F(15, "Oven 1", 210, 2), {"temp_out_of_limit": True, "rejects_over_limit": False})
    s3 = post_parse(sample["s3"])
    assert (s3["status"], s3["ask"]) == ("need_field", "temperature_c")
    s3b = post_parse(sample["s3b"], draft=s3["fields"], expect=s3["ask"])
    assert (s3b["status"], s3b["fields"]) == ("complete", F(16, "Oven 2", 175, 4))
    s4 = post_parse(sample["s4"])
    assert (s4["status"], s4["fields"], s4["flags"]) == (
        "complete", F(17, "Oven 2", 185, 7), {"temp_out_of_limit": False, "rejects_over_limit": True})


def test_unknown_station_is_404():
    r = client.post("/api/parse", json={"station_id": "nope", "text": "batch 5"})
    assert r.status_code == 404 and r.json()["error"] == "unknown_station"


# Inputs beyond the table.
def test_known_limit_reads_hundred_and_three_rejects():  # PRD 4.6, "Known limit, accepted"
    body = post_parse("batch 5 oven 1 ek sau teen reject")
    assert (body["status"], body["ask"], body["fields"]["rejects"]) == ("need_field", "temperature_c", 103)


def test_punctuation_only_is_no_speech():
    assert post_parse(" ... । ")["status"] == "no_speech"


def test_all_null_draft_counts_as_no_draft():
    assert post_parse("", draft=F(None, None, None, None))["status"] == "no_speech"


def test_draft_values_are_checked_again():
    body = post_parse("", draft=F(18, "Oven 9", 900, 1))
    assert body["fields"] == F(18, None, None, 1)
    assert body["problems"] == [{"field": "temperature_c", "value": 900, "reason": "impossible"},
                                {"field": "machine", "value": "Oven 9", "reason": "unknown_machine"}]


def test_newer_turn_overrides_draft():
    body = post_parse("batch bees", draft=F(16, "Oven 2", 175, 4))
    assert (body["status"], body["fields"]["batch_no"]) == ("complete", 20)


def test_machine_word_without_number_keeps_draft_machine():
    body = post_parse("oven", draft=F(16, "Oven 2", 175, 4))
    assert (body["status"], body["fields"]["machine"]) == ("complete", "Oven 2")


def test_uncertain_machine_word_without_number_suggests_lowest():
    body = post_parse("batch 5 open temperature 180 3 reject")
    assert (body["status"], body["suggest"], body["problems"]) == (
        "confirm_machine", {"field": "machine", "value": "Oven 1"}, [])


def test_expect_machine_bare_unknown_number_asks_to_confirm():
    body = post_parse("teen", draft=F(18, None, 180, 1), expect="machine")
    assert (body["status"], body["suggest"]["value"]) == ("confirm_machine", "Oven 2")


def test_expect_ignored_when_two_numbers_left():
    body = post_parse("ek do", draft=F(16, "Oven 2", None, 4), expect="temperature_c")
    assert (body["status"], body["ask"]) == ("need_field", "temperature_c")


@pytest.mark.parametrize("text, batch", [
    ("batch १४", 14),       # Devanagari digits
    ("batch ২৫", 25),       # another script's decimal digits
    ("batch 14c", 14),       # digit then letter
    ("batch ²", None),       # superscript: isdigit() but not a decimal, must not crash
    ("batch 1" + "0" * 990, None),   # digit strings over 9 long are not numbers (the endpoint caps text at 1000)
])
def test_digit_tokens(text, batch):
    assert post_parse(text)["fields"]["batch_no"] == batch


def test_digits_over_int_limit_do_not_crash():  # over Python's 4300-digit int() limit, called directly
    assert parser.parse("batch 1" + "0" * 5000, config.STATION)["fields"]["batch_no"] is None


@pytest.mark.parametrize("text, batch", [
    ("batch twenty", 20),             # bare English tens
    ("batch sau", 100),               # bare "sau" = 100 (PRD 4.2)
    ("batch hazaar", 1000),           # bare "hazaar"
    ("batch do hazaar paanch sau", 2500),  # thousand with a remainder
    ("batch do sau", 200),            # hundred word last in the text
    ("batch चौ‍दह", 14),         # zero-width joiner inside a word (PRD 4.1 step 4)
    ("batch kal 14", None),           # another word between keyword and number breaks the pair
])
def test_number_shapes(text, batch):
    assert post_parse(text)["fields"]["batch_no"] == batch


def test_first_machine_word_wins():
    assert post_parse("batch 5 oven 1 oven 2 180 degree 3 reject")["fields"]["machine"] == "Oven 1"


def test_pair_rule_consumes_both_words():
    # "one" joins "eighty five"; it must not be left over to answer the expected field.
    body = post_parse("one eighty five degree", draft=F(5, "Oven 1", None, None), expect="rejects")
    assert body["fields"] == F(5, "Oven 1", 185, None)
    assert (body["status"], body["ask"]) == ("need_field", "rejects")


def test_unknown_machine_clears_draft_machine():
    body = post_parse("oven teen", draft=F(16, "Oven 2", 175, 4))
    assert body["status"] == "confirm_machine" and body["fields"]["machine"] is None


def test_out_of_range_batch_is_impossible():
    body = post_parse("batch 12345 oven 1 180 degree 2 reject")
    assert body["problems"] == [{"field": "batch_no", "value": 12345, "reason": "impossible"}]
    assert (body["status"], body["ask"]) == ("need_field", "batch_no")


# Audit PARSE-2: a decimal point or a thousands comma must not split a number (every field is a whole number).
@pytest.mark.parametrize("text, fields", [
    ("batch 14 oven 2 180.5 degree 3 reject", F(14, "Oven 2", 180, 3)),     # decimal part is cut
    ("batch 14 oven 2 180.25 degree 3 reject", F(14, "Oven 2", 180, 3)),    # all of it
    ("batch 14 oven 2 १८०.५ डिग्री 3 reject", F(14, "Oven 2", 180, 3)),     # Devanagari digits too
    ("batch 14 oven 2 180 degree 1,000 reject", F(14, "Oven 2", 180, 1000)),
    ("batch 1,250 oven 2 180 degree 3 reject", F(1250, "Oven 2", 180, 3)),
    ("batch 1,2500 oven 2 180 degree 3 reject", F(1, "Oven 2", 180, 3)),   # not a thousands group: the comma is a pause
    ("batch 1,25 oven 2 180 degree 3 reject", F(1, "Oven 2", 180, 3)),
    ("Batch 14. Oven 2, 180 degree, 3 reject.", F(14, "Oven 2", 180, 3)),  # a full stop before a space stays a pause
])
def test_decimal_and_thousands(text, fields):
    assert post_parse(text)["fields"] == fields


# Audit PARSE-3: a letter followed by a digit is split, as a digit followed by a letter already was.
@pytest.mark.parametrize("text, fields", [
    ("batch 14 oven2 180 degree 3 reject", F(14, "Oven 2", 180, 3)),
    ("batch14 oven 2 180 degree 3 reject", F(14, "Oven 2", 180, 3)),
    ("बैच 14 ओवन2 180 डिग्री 3 रिजेक्ट", F(14, "Oven 2", 180, 3)),
])
def test_letter_then_digit(text, fields):
    body = post_parse(text)
    assert (body["status"], body["fields"]) == ("complete", fields)


# Audit PARSE-4: "none" answers to "Kitne reject hue?" mean 0.
D = F(14, "Oven 2", 180, None)


@pytest.mark.parametrize("text, rejects", [
    ("ek bhi nahi", 0),     # "not even one"
    ("koi nahi", 0),
    ("nahi", 0),
    ("ek bhi nahi hai", 0),
    ("nahi teen", 3),       # another number is still the answer
    ("do", 2),
    ("ek", 1),              # "one" without a none-word is one
    ("nahi, teen reject", 3),  # a reject count said with its keyword wins over the none-word
])
def test_none_answers_rejects(text, rejects):
    body = post_parse(text, draft=D, expect="rejects")
    assert (body["status"], body["fields"]["rejects"]) == ("complete", rejects)


def test_none_answer_only_for_the_rejects_question():
    body = post_parse("koi nahi", draft=F(14, "Oven 2", None, None), expect="temperature_c")
    assert (body["status"], body["fields"]["temperature_c"], body["fields"]["rejects"]) == ("need_field", None, None)


def test_none_answer_keeps_a_rejects_value_from_the_draft():
    assert post_parse("koi nahi", draft=F(14, "Oven 2", 180, 5), expect="rejects")["fields"]["rejects"] == 5


def test_none_answer_marathi():
    body = parser.parse("काही नाही", config.STATION, draft=D, expect="rejects", lang="mr")
    assert (body["status"], body["fields"]["rejects"]) == ("complete", 0)


# B1's report: a number directly followed by a degree word is the temperature, never the machine's number, so
# "batch 12, machine, 220 degree, 4 reject" asks for the machine and keeps 220. Checked on both stations' machine
# words in every pack. MOULDING mirrors the Moulding Line in B1's server/domain/stations.json.
MOULDING = {
    "id": "moulding-line", "name": "Moulding Line", "operator": "Imran",
    "machines": [{"name": f"Machine {n}", "name_hi": f"मशीन {n}", "type": "machine", "number": n} for n in (1, 2, 3)],
    "machine_aliases": {"machine": ["machine", "mashin", "masheen", "मशीन", "मशिन"]},
    "limits": {"temperature_c": {"min": 200, "max": 240}, "rejects": {"max": 10}},
}
# (lang, batch, degree, reject, oven word, machine word): each pack's own keywords; Latin "machine" where the
# pack's script is not Devanagari, since a station alias in another script would be refused as the wrong language.
WORDS = [
    ("hi", "batch", "degree", "reject", "oven", "machine"),
    ("hi", "बैच", "डिग्री", "रिजेक्ट", "ओवन", "मशीन"),
    ("mr", "बॅच", "अंश", "रिजेक्ट", "ओव्हन", "मशीन"),
    ("gu", "બેચ", "ડિગ્રી", "રિજેક્ટ", "ઓવન", "machine"),
    ("ta", "பேட்ச்", "டிகிரி", "ரிஜெக்ட்", "ஓவன்", "machine"),
]


@pytest.mark.parametrize("station", [config.STATION, MOULDING], ids=["oven", "machine"])
@pytest.mark.parametrize("lang, batch, degree, reject, oven, machine", WORDS, ids=[f"{w[0]}-{w[1]}" for w in WORDS])
@pytest.mark.parametrize("comma", [True, False], ids=["commas", "no-commas"])
def test_number_before_degree_is_never_the_machine(station, lang, batch, degree, reject, oven, machine, comma):
    word = oven if station is config.STATION else machine
    sep = ", " if comma else " "
    body = parser.parse(sep.join([f"{batch} 12", word, f"220 {degree}", f"4 {reject}"]), station, lang=lang)
    assert (body["status"], body["ask"], body["suggest"], body["problems"]) == ("need_field", "machine", None, [])
    assert body["fields"] == F(12, None, 220, 4)


@pytest.mark.parametrize("text, station, fields", [
    ("batch baarah, machine, do sau bees degree, chaar reject", MOULDING, F(12, None, 220, 4)),  # number words
    ("batch 12 machine 2 220 degree 4 reject", MOULDING, F(12, "Machine 2", 220, 4)),  # a machine number before it still counts
    ("batch 12 oven 2 180 degree 4 reject", config.STATION, F(12, "Oven 2", 180, 4)),
])
def test_machine_number_and_degree(text, station, fields):
    assert parser.parse(text, station)["fields"] == fields


@pytest.mark.parametrize("text", [
    "batch solah, machine ek, saadhe do sau degree, teen reject",
    "बैच सोलह, मशीन एक, साढ़े दो सौ डिग्री, तीन रिजेक्ट",
])
def test_record_with_half_hundred_modifier(text):
    body = parser.parse(text, MOULDING, lang="hi")
    assert body["fields"] == F(16, "Machine 1", 250, 3)
    assert body["status"] == "complete"
    assert body["flags"]["temp_out_of_limit"] is True


@pytest.mark.parametrize("phrase, value", [
    ("saadhe teen sau", 350), ("sadhe do sau", 250), ("sade do sau", 250),
    ("साढे दो सौ", 250), ("साडे दो सौ", 250), ("dedh sau", 150),
])
def test_half_hundred_temperature(phrase, value):
    assert parser.parse(f"{phrase} degree", config.STATION)["fields"]["temperature_c"] == value


def test_record_with_pachahattar_transcript():
    body = parser.parse("Batch pandrah, oven ek, ek sau pachahattar degree, do reject", config.STATION)
    assert body["fields"] == F(15, "Oven 1", 175, 2)
    assert body["status"] == "complete"


def test_transcript_missing_batch_keeps_other_values():
    body = parser.parse("ech bayaalis ovan ek ek sau athahattar degree chaar rijekt", config.STATION)
    assert body["fields"] == F(None, "Oven 1", 178, 4)
    assert (body["status"], body["ask"]) == ("need_field", "batch_no")


@pytest.mark.parametrize("word, value", [
    ("pachhattar", 75), ("athhattar", 78), ("pachaas", 50), ("pachaasi", 85),
    ("bayaalis", 42), ("bayaalees", 42), ("baarah", 12), ("pachchees", 25), ("sola", 16),
    ("chihattar", 76), ("sattahattar", 77), ("unyasi", 79),
])
def test_transcript_number_spellings(word, value):
    assert parser.parse(f"{word} reject", config.STATION)["fields"]["rejects"] == value


@pytest.mark.parametrize("phrase", ["ek sau xyzzy", "do sau xyzzy", "एक सौ xyzzy"])
def test_unknown_hundred_tail_asks_for_temperature(phrase):
    body = parser.parse(f"batch solah, oven do, {phrase} degree, chaar reject", config.STATION)
    assert body["fields"] == F(16, "Oven 2", None, 4)
    assert (body["status"], body["ask"]) == ("need_field", "temperature_c")


@pytest.mark.parametrize("text, station, fields, ask", [
    ("बैच सेवेन्टीन, ओवन टू, वन एटी फाइव डिग्री, सात रिजेक्ट", config.STATION,
     F(17, "Oven 2", 185, 7), None),
    ("बैच ट्वेंटी थ्री ओवन वन एक सौ अस्सी डिग्री दो रिजेक्ट", config.STATION,
     F(23, "Oven 1", 180, 2), None),
    ("एच ट्वेंटी वन मशीन थ्री टू ट्वेंटी डिग्री फोर रिजेक्ट", MOULDING,
     F(None, "Machine 3", 220, 4), "batch_no"),
])
def test_devanagari_english_number_transcripts(text, station, fields, ask):
    body = parser.parse(text, station, lang="hi")
    assert body["fields"] == fields
    assert body["ask"] == ask
    assert body["status"] == ("need_field" if ask else "complete")
    assert body["flags"]["rejects_over_limit"] is (fields["rejects"] > station["limits"]["rejects"]["max"])


@pytest.mark.parametrize("phrase, value", [("वन एटी फाइव", 185), ("टू ट्वेंटी", 220)])
def test_devanagari_english_temperature_pairs(phrase, value):
    assert parser.parse(f"{phrase} डिग्री", config.STATION)["fields"]["temperature_c"] == value
