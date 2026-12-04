# PARSERFIX (gpt-6.1-sol, medium)

Branch `gawah/parserfix` from `gawah/l0`, worktree `../gawah-wt/parserfix`. Read `common.md` first and follow its rules (test first with the `tdd` skill, no network or keys, plain-English commit ending with the Codex co-author line, update `docs/WORK_LOG.md` and the `Lane status` table in `docs/HANDOFF.md`).

**You own only** `server/domain/parser/`, `server/domain/lang/` and their tests (`tests/test_parser.py`, `tests/test_numbers.py`, `tests/test_lang_*.py`). Do not edit contracts, stations.json, the schema or any route.

**Where this comes from.** On 4 Dec the real recordings were transcribed with gemini-3.8-flash (non-live stand-in for Gemini Live) and run through `parser.parse(text, station, lang="hi")`. The parser misses below are cases where the transcript was right and the parser was wrong or silently wrong. Full data: `gawah-lanes/bench-early/results_voice.json`. Baseline to beat: Devanagari transcripts 15/22 quiet and 11/12 noisy whole rows; Roman transcripts 16/22 quiet and 11/12 noisy. Parsing the script text itself gave 21/22 quiet, so the parser alone has one gap there (item 1).

For each item: write the failing test first (using the real transcript text given), watch it fail, then add the words or rule. Keep `.venv\Scripts\python -m pytest -q` green throughout.

## 1. "saadhe N sau" is ignored: 250 comes back as 200 (silent wrong value)

- Clip: quiet r15, station `moulding-line`.
- Real transcript (Roman): `batch solah, machine ek, saadhe do sau degree, teen reject`
- Real transcript (Devanagari): `बैच सोलह, मशीन एक, साढ़े दो सौ डिग्री, तीन रिजेक्ट`
- Expected: batch_no 16, machine "Machine 1", temperature_c 250, rejects 3, flag `temp_out_of_limit` true, status `complete`.
- Got: temperature_c 200 (the word "saadhe" is dropped, "do sau" read as 200). `saadhe teen sau` gives 300 instead of 350.
- Fix: the pack has `half_hundred` for "dedh" and "dhai" only. Add a rule for "saadhe" = N hundred + 50 for N from 1 to 9 in `server/domain/parser/__init__.py` (`_below_thousand`), with the word list in the packs (`hi.json`; look at whether `mr.json` needs the Marathi equivalent, but only change it if its tests stay green): roman `saadhe sadhe sade`, Devanagari `साढ़े साढे साडे`. Also check "saadhe teen hazaar" style is not broken.
- Tests: the two real transcripts above; plus `saadhe teen sau degree` -> 350, `sadhe do sau` -> 250, `साढे दो सौ` -> 250 (no nukta), and that `dedh sau` is still 150.

## 2. Spelling variant "pachahattar" reads as 100 (silent wrong value)

- Clip: quiet r02, station `oven-line`.
- Real transcript (Roman): `Batch pandrah, oven ek, ek sau pachahattar degree, do reject`
- Expected: batch_no 15, machine "Oven 1", temperature_c 175, rejects 2.
- Got: temperature_c 100, status `complete`, flag `temp_out_of_limit` true. The unknown word after "ek sau" is dropped and the bare "ek sau" is kept.
- Fix: add `pachahattar` to the pack's 75 spellings (`hi.json` words and, if the table is generated, the colloquial list). Gemini also writes `pachhattar`, `athhattar`, `pachaas`, `pachaasi`, `bayaalis`, `bayaalees`, `baarah`, `pachchees`, `sola`: the last ones already parse (checked); keep tests for them so they stay. Sweep the 70s, 80s and 90s for other likely spellings of the same shape (for example `chihattar`, `sattahattar`, `unyasi`; check each against the pack first, I did not test these) and add what the CLDR table lacks.
- Tests: the real transcript above; the real quiet r06 transcript `ech bayaalis ovan ek ek sau athahattar degree chaar rijekt` must still give temperature_c 178 and rejects 4 (batch is missing in that transcript, see "Not a parser problem").
- 2b (guard, do it if no existing test breaks, else report instead): "ek sau" or "do sau" followed by a word the parser does not know, then "degree", must not complete with 100 or 200. Expected: temperature_c stays None and the status asks for the temperature. Test: `batch solah, oven do, ek sau xyzzy degree, chaar reject` -> temperature_c None, ask `temperature_c`. Reason: a silently wrong temperature is worse than a follow-up question.

## 3. Devanagari spellings of English number words are not numbers

The Devanagari transcript writes English numbers phonetically. The Roman path handles them; Devanagari does not. Hinglish lines fail only because of this.

- Clip: quiet r20, `oven-line`. Real transcript (Devanagari): `बैच सेवेन्टीन, ओवन टू, वन एटी फाइव डिग्री, सात रिजेक्ट`. Expected: batch_no 17, machine "Oven 2", temperature_c 185, rejects 7, `rejects_over_limit` true. Got: batch_no None, machine None, temperature_c None, rejects 7.
- Clip: quiet r22, `oven-line`. Real transcript: `बैच ट्वेंटी थ्री ओवन वन एक सौ अस्सी डिग्री दो रिजेक्ट`. Expected: batch_no 23, machine "Oven 1", temperature_c 180, rejects 2. Got: batch_no None, machine None.
- Clip: quiet r21, `moulding-line`. Real transcript: `एच ट्वेंटी वन मशीन थ्री टू ट्वेंटी डिग्री फोर रिजेक्ट`. Expected after the fix: machine "Machine 3", temperature_c 220, rejects 4, batch_no None and ask `batch_no` (the word "batch" was heard as "एच", see below). Got: everything None except ask.
- Fix: add the Devanagari spellings of the English number words to the Hindi pack as `en`-tagged words so the "one eighty five" pair rule and "two twenty" apply (`EN_SMALL` and `EN_TENS` in `server/domain/parser/__init__.py` are the Latin-only tables; add a pack key such as `english_numbers`, validated by `tests/test_lang_packs.py`, rather than hard-coding Devanagari in the parser). Words to add:
  - 0 to 19: `ज़ीरो वन टू थ्री फोर फाइव सिक्स सेवन एट नाइन टेन इलेवन ट्वेल्व थर्टीन फोर्टीन फिफ्टीन सिक्सटीन सेवेन्टीन सेवनटीन एटीन नाइनटीन`
  - tens: `ट्वेंटी थर्टी फोर्टी फिफ्टी सिक्स्टी सेवेंटी सेवन्टी एटी एइटी नाइंटी नाइनटी`; `हंड्रेड`, `थाउजेंड`.
  - Devanagari "ओवन" and "मशीन" already bind as machines; do not touch them.
- Tests: the three real transcripts above; plus `वन एटी फाइव डिग्री` alone gives 185 and `टू ट्वेंटी डिग्री` gives 220 for temperature.
- Note for the report: "एटी" is how the model wrote "eighty"; if you think "एटी" is too risky for another word, say so in the report instead of dropping the test.

## Not a parser problem (transcription errors; do not change the parser for these)

These are the model hearing the wrong word. They belong to the Live agent prompt and speech-hint work, not to this lane.
- quiet r06: "batch" heard as "ech" / "एच". Parser correctly asks for batch_no.
- quiet r18: "batch" heard as "H" / "एच". Parser asks for batch_no where the script expected ask_rejects, because the batch was lost.
- quiet r21: "batch 21" heard as "H twenty one" / "एच ट्वेंटी वन" (see item 3 for the separate parser gap).
- quiet r09 and noisy r09: "nau reject" (nine) heard as "no reject" / "नो रिजेक्ट". The parser asks for rejects, which is the safe behaviour. Do not turn "no reject" into 0.
- Harmless spelling differences that already parse: "ovan", "avan" (oven), "rijekt", "sola", "pachaas", "bayaalees", "athhattar".

## Done when

- The new tests fail first and then pass; `.venv\Scripts\python -m pytest -q` is green.
- Re-running the early bench gives at least: script-text quiet 22/22 and Devanagari and Roman transcripts of r02, r15, r20, r22 whole-row correct (`.venv\Scripts\python.exe gawah-lanes\bench-early\run_voice.py` re-uses the saved transcripts, so it costs nothing).
- Report: files changed, tests before and after, anything in this brief you could not do.
