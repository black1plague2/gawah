"""The deterministic voice parser for any register: numbers, aliases, choices, one question at a time."""
import pytest

from server.registers import builtin, store, voice
from server.registers.template import RegisterTemplate

from registers_fixtures import MAINTENANCE, PRESSURE, STATION

STATION_OVEN = store.get_station("default", "oven-line")
PROD = builtin.for_station(builtin.PRODUCTION, STATION_OVEN)
MAINT = RegisterTemplate.model_validate(MAINTENANCE)
PRESS = RegisterTemplate.model_validate(PRESSURE)


def say(text, template=PROD, station=STATION_OVEN, **kwargs):
    return voice.parse(template, station, text, **kwargs)


def test_the_production_register_hears_what_the_original_parser_hears():
    r = say("Batch chaudah, oven do, ek sau assi degree, teen reject")
    assert (r["status"], r["values"], r["ask"]) == ("complete", {
        "batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 3}, None)
    assert r["say"]["text"] == "बैच नंबर 14, मशीन ओवन 2, तापमान 180 डिग्री, रिजेक्ट 3। सही है?"
    assert r["say"]["lang"] == "hi-IN" and r["say"]["roman"].endswith("Sahi hai?")


def test_devanagari_words_and_digits_both_work():
    r = say("बैच चौदह ओवन दो एक सौ अस्सी डिग्री तीन रिजेक्ट")
    assert r["values"] == {"batch_no": 14, "machine": "Oven 2", "temperature_c": 180, "rejects": 3}
    assert say("batch 7 oven 1 temperature 175 rejects 0")["values"]["rejects"] == 0


def test_a_missing_value_is_asked_alone_and_the_next_answer_fills_it():
    r = say("batch 14 oven 2 temperature 180")
    assert (r["status"], r["ask"], r["say"]["text"]) == ("need_field", "rejects", "रिजेक्ट बताइए?")
    done = say("3", draft=r["values"], expect="rejects")
    assert done["status"] == "complete" and done["values"]["rejects"] == 3


@pytest.mark.parametrize("words", ["koi reject nahi", "nahi", "nil", "no reject"])
def test_none_means_zero_for_a_field_where_zero_makes_sense(words):
    draft = {"batch_no": 14, "machine": "Oven 2", "temperature_c": 180}
    assert say(words, draft=draft, expect="rejects")["values"]["rejects"] == 0


def test_pata_nahi_is_not_a_zero():
    draft = {"batch_no": 14, "machine": "Oven 2", "temperature_c": 180}
    assert "rejects" not in say("pata nahi", draft=draft, expect="rejects")["values"]


def test_zero_is_not_invented_where_the_minimum_is_above_zero():
    r = say("batch nahi", draft={"machine": "Oven 2", "temperature_c": 180, "rejects": 1}, expect="batch_no")
    assert "batch_no" not in r["values"] and r["ask"] == "batch_no"


def test_an_impossible_value_is_dropped_and_asked_again():
    r = say("batch 14 oven 2 temperature 500 rejects 3")
    assert r["ask"] == "temperature_c" and "temperature_c" not in r["values"]
    assert r["problems"] == [{"field": "temperature_c", "value": 500, "reason": "impossible"}]


def test_flags_follow_the_rules_while_the_draft_is_read_back():
    r = say("batch 14 oven 2 temperature 210 rejects 9")
    assert r["status"] == "complete" and r["flags"] == {"temp_out_of_limit": True, "rejects_over_limit": True}
    assert r["review"] is False  # flags do not hold the entry


def test_a_new_turn_overwrites_one_value_and_keeps_the_rest():
    first = say("batch 14 oven 2 temperature 180 rejects 3")
    second = say("temperature 185", draft=first["values"])
    assert second["values"] == {**first["values"], "temperature_c": 185} and second["status"] == "complete"


def test_nothing_heard_is_not_guessed():
    assert say("")["status"] == "no_speech"
    assert say("kuch bhi")["status"] == "not_understood"
    assert say("kuch bhi")["values"] == {}


def test_text_in_another_indian_script_is_refused_not_guessed():
    r = say("பேட்ச் 14")
    assert r["status"] == "not_understood" and r["hint"] == "wrong_language"


# ---- another register: choice, yes/no, text, units ----

def test_maintenance_by_voice_with_choices_units_and_yes_no():
    r = say("machine press 2 repair haan downtime 25 minute", MAINT, STATION)
    assert r["values"] == {"machine": "Press 2", "repaired": True, "downtime_min": 25} and r["status"] == "complete"
    assert say("press 1 repair nahi 90 minute", MAINT, STATION)["values"] == {
        "machine": "Press 1", "repaired": False, "downtime_min": 90}


def test_hindi_machine_names_and_numbers_for_a_stations_own_machines():
    r = say("प्रेस दो मरम्मत हाँ बंद पच्चीस मिनट", MAINT, STATION)
    assert r["values"] == {"machine": "Press 2", "repaired": True, "downtime_min": 25}


def test_the_question_for_a_choice_lists_the_options_and_a_yes_no_asks_yes_or_no():
    r = say("downtime 25 minute", MAINT, STATION)
    assert r["ask"] == "machine" and r["say"]["text"] == "मशीन बताइए: प्रेस 1, प्रेस 2?"
    r = say("press 1 downtime 25 minute", MAINT, STATION)
    assert r["ask"] == "repaired" and r["say"]["text"] == "मरम्मत? हाँ या नहीं?"
    assert say("haan", MAINT, STATION, draft=r["values"], expect="repaired")["status"] == "complete"


def test_a_text_answer_is_taken_whole_only_when_it_is_the_answer_to_that_question():
    full = {"machine": "Press 1", "repaired": True, "downtime_min": 5}
    r = say("belt toot gayi 2 baar", MAINT, STATION, draft=full, expect="problem")
    assert r["values"]["problem"] == "belt toot gayi 2 baar"
    assert "problem" not in say("belt toot gayi", MAINT, STATION, draft=full)["values"]


def test_an_optional_field_is_never_asked():
    r = say("press 1 repair haan 5 minute", MAINT, STATION)
    assert r["status"] == "complete" and "severity" not in r["values"]
    assert say("press 1 repair haan 5 minute severity high", MAINT, STATION)["values"]["severity"] == "high"


def test_a_bare_number_picks_a_numeric_choice_only_when_it_answers_that_question():
    t = RegisterTemplate.model_validate({"id": "g", "name_en": "G", "fields": [
        {"key": "line", "label_en": "Line", "label_hi": "लाइन", "type": "choice", "choices": ["1", "2"],
         "spoken_aliases": ["line"]}]})
    assert say("2", t, None)["status"] == "not_understood"
    assert say("2", t, None, expect="line")["values"] == {"line": "2"}


def test_a_dial_field_in_another_unit_is_heard_by_its_own_words():
    r = say("pressure 8 bar approved yes", PRESS, STATION)
    assert r["values"] == {"pressure": 8, "approved": True}
    assert r["review"] is False
    assert say("pressure 14 bar approved yes", PRESS, STATION)["review"] is True  # outside 4 to 12 holds it


def test_photo_and_qr_fields_are_left_to_the_camera():
    t = RegisterTemplate.model_validate({"id": "c", "name_en": "C", "fields": [
        {"key": "qty", "label_en": "Qty", "label_hi": "मात्रा", "type": "number", "spoken_aliases": ["qty"]},
        {"key": "pic", "label_en": "Photo", "label_hi": "फोटो", "type": "photo"}]})
    r = say("qty 5", t, None)
    assert (r["status"], r["ask"]) == ("need_attachment", "pic")
    done = voice.parse(t, None, "", draft=r["values"], attachments={"pic": "/photos/" + "a" * 32 + ".jpg"})
    assert done["status"] == "complete"


def test_the_prompt_text_lists_the_fields():
    text = voice.instruction_block(MAINT, STATION)
    assert "Maintenance" in text and "`downtime_min`" in text and "one of Press 1, Press 2" in text
    assert "optional" in text and "required" in text
    assert "Press 1" in voice.vocabulary(MAINT, STATION) and "minutes" in voice.vocabulary(MAINT, STATION)
