"""Gawah parser (PRD section 4).

No network, database or file access when called. The station comes in as an argument, so tests call
`parse` and `confirm` directly as well as through the endpoint. The words of each language come from
its language pack (server/domain/lang/<code>.json, loaded once by server/config.py): keywords, number
words, yes and no words, machine names and prompts. English words and digits are understood in
every language and stay in this file. Adding a language is adding a pack, not code.
Ported from the reference parser written alongside the spec.
"""
import re
import unicodedata
from types import SimpleNamespace

from ... import config

ORDER = ["batch_no", "machine", "temperature_c", "rejects"]
RANGES = {"batch_no": (1, 9999), "temperature_c": (0, 400), "rejects": (0, 1000)}


def norm(tok):
    """One normal form per token (PRD 4.1 steps 4 and 5)."""
    # NFD first, so a letter stored with its nukta built in (ड़ as one code point, Marathi ऱ) loses it too.
    t = unicodedata.normalize("NFD", tok.lower()).replace("़", "").replace("ँ", "ं")  # nukta; chandrabindu -> anusvara
    t = t.replace("‌", "").replace("‍", "")  # zero-width non-joiner and joiner
    if t.isascii():
        t = t.replace("aa", "a").replace("ee", "i").replace("oo", "u")
    return t


def words(*ws):
    return {norm(w) for w in ws}


# English, understood in every language. A pack adds its own words to each of these.
EN_SMALL = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen " \
           "sixteen seventeen eighteen nineteen".split()
EN_TENS = {norm(w): v for w, v in zip("twenty thirty forty fifty sixty seventy eighty ninety".split(),
                                      range(20, 100, 10))}
EN_KEY = {
    "batch": words("batch"),
    "degree": words("degree", "degrees", "celsius", "centigrade"),
    "temperature": words("temperature", "temp"),
    "reject": words("reject", "rejects", "rejected", "rejection"),
    "none": words("nil"),
    "any": set(),  # the pack's word for "no ..." before "reject" (Hindi "koi")
}
EN_SKIP = words("number", "no", "and", "the", "is", "was")
EN_YES = words("yes", "yeah", "ok", "okay")
EN_NO = words("no", "not")
EN_UNSURE = ["no idea"]  # "I don't know" phrases that hold a no-word
# Hindi tag "na" ("haan na" = "yes, of course"). ponytail: in code because packs have no key for it;
# a pack key ("tags") is the upgrade when a second language needs one.
TAG_NA = words("na", "ना")
# "sawa sau" = 125, "paune do sau" = 175. In code like TAG_NA: packs have no key for them yet.
SAWA = words("sawa", "सवा")
PAUNE = words("paune", "paun", "पौने")
FILLER = words("bilkul", "बिलकुल", "बिल्कुल")  # "reject bilkul nahi": softens the none-word, says nothing else

DEVA_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")  # other scripts' digits need no table: int() reads them
PUNCT = re.compile(r"[°,.;:!?।|/\\()\[\]\"'’‘“”\-–—]")
PAUSE = re.compile(r"[,;.!?।]")  # a number is never joined across one of these
THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")  # "1,250" is one number, not a pause
DECIMAL = re.compile(r"(\d)\.\d+")  # "180.5" -> "180": every field is a whole number
INDIC = (0x0900, 0x0DFF)  # Devanagari to Sinhala: the blocks of the scripts a pack can be written in


def _tokens(text):
    """PRD 4.1: digits, punctuation, digit-letter split, then `norm` on every token.
    Also returns the indexes of the tokens that start after a comma or a full stop."""
    toks, pauses = [], set()
    for part in PAUSE.split(DECIMAL.sub(r"\1", THOUSANDS.sub("", text.translate(DEVA_DIGITS)))):
        pauses.add(len(toks))
        part = re.sub(r"(?<=\d)(?=[^\d\s])|(?<=[^\d\s])(?=\d)", " ", PUNCT.sub(" ", part))  # "180c", "oven2"
        toks += [norm(t) for t in part.split()]
    return toks, pauses


def tokenize(text):
    return _tokens(text)[0]


def _compile(pack):
    """A language pack as the lookup tables the parser uses."""
    n = pack["numbers"]
    small = {}  # normalised word -> (value, "native" | "en")
    for value, spellings in n["words"].items():
        for w in spellings.split():
            small[norm(w)] = (int(value), "native")
    small[norm("zero")] = (0, "en")
    for v, w in enumerate(EN_SMALL, 1):
        small[norm(w)] = (v, "en")
    english = n.get("english_numbers", {})
    for value, spellings in english.get("small", {}).items():
        for w in spellings.split():
            small[norm(w)] = (int(value), "en")
    tens = dict(EN_TENS)
    for value, spellings in english.get("tens", {}).items():
        tens.update({norm(w): int(value) for w in spellings.split()})
    # Whole phrases for 0 to 999 (generated from CLDR) plus the pack's hand-written colloquial forms,
    # keyed by the phrase with its spaces removed: a recogniser may join or split a compound number.
    table, longest = {}, 0
    phrases = list((n["table"] or {}).items()) + [(c["phrase"], c["value"]) for c in n["colloquial"]]
    for phrase, value in phrases:
        toks = tokenize(phrase)
        if table.setdefault("".join(toks), value) != value:
            raise ValueError(f"language pack {pack['code']}: {phrase!r} stands for two numbers")
        longest = max(longest, len(toks))
    lo, hi = (int(pack["script"][k], 16) for k in ("first", "last"))
    return SimpleNamespace(
        code=pack["code"], locale=pack["locale"], prompts=pack["prompts"], machines=pack["machines"],
        join=pack["or"], small=small, tens=tens, table=table,
        max_run=longest + 2 if table else 0,  # ponytail: a number split into more pieces than this is not joined
        hundred=words("hundred", *n["hundred"], *english.get("hundred", [])),
        thousand=words("thousand", *n["thousand"], *english.get("thousand", [])),
        half_hundred={norm(w): v for w, v in n["half_hundred"].items()},  # "dedh sau" = 150, "dhai sau" = 250
        half_more=words(*n.get("half_more", [])),
        key={role: en | words(*pack["keywords"][role]) for role, en in EN_KEY.items()},
        skip=EN_SKIP | words(*pack["keywords"]["skip"]),
        yes=EN_YES | words(*pack["yes"]), no=EN_NO | words(*pack["no"]),
        unsure=[tokenize(phrase) for phrase in EN_UNSURE + pack["unsure"]],
        script=(lo, hi),
    )


PACKS = {code: _compile(pack) for code, pack in config.LANGS.items()}


def _other_script(text, P):
    """True when the text holds a letter of an Indic script that is not the selected language's.
    Only letters and vowel signs count, so Latin, every script's digits and the danda (। sits in
    the Devanagari block but every Indic script uses it) are always allowed. Hindi and Marathi share
    Devanagari, so this check cannot tell those two apart: it catches a Tamil sentence on a Hindi
    station, not a Marathi one."""
    lo, hi = P.script
    return any(INDIC[0] <= ord(c) <= INDIC[1] and not lo <= ord(c) <= hi
               and unicodedata.category(c)[0] in "LM" for c in text)


def _small(toks, i, P):
    """A number below 100 starting at toks[i] -> (value, next index, language), or None."""
    if i >= len(toks):
        return None
    t = toks[i]
    if t in P.small:
        return P.small[t][0], i + 1, P.small[t][1]
    if t in P.tens:  # "eighty five" = 85, including a pack's phonetic English spellings
        nxt = P.small.get(toks[i + 1]) if i + 1 < len(toks) else None
        if nxt and nxt[1] == "en" and 1 <= nxt[0] <= 9:
            return P.tens[t] + nxt[0], i + 2, "en"
        return P.tens[t], i + 1, "en"
    return None


def _phrase(toks, i, pauses, P):
    """The longest run of tokens from toks[i] that, joined, is a phrase of the pack's number table."""
    for j in range(min(len(toks), i + P.max_run), i, -1):
        value = P.table.get("".join(toks[i:j]))
        if value is not None and not pauses & set(range(i + 1, j)):
            return value, j, "native"
    return None


def _below_thousand(toks, i, pauses, P):
    g = _phrase(toks, i, pauses, P)
    if g:
        return g
    t = toks[i]
    if t in P.half_more:
        head = _small(toks, i + 1, P)
        if head and 1 <= head[0] <= 9 and head[1] < len(toks) and toks[head[1]] in P.hundred \
                and not pauses & set(range(i + 1, head[1] + 1)):
            return head[0] * 100 + 50, head[1] + 1, "native"
    if t in SAWA or t in PAUNE:  # a quarter more or less than the hundred that follows
        head = _small(toks, i + 1, P)
        j = head[1] if head and 1 <= head[0] <= 9 else i + 1
        if j < len(toks) and toks[j] in P.hundred and not pauses & set(range(i + 1, j + 1)):
            n = head[0] if j > i + 1 else 1
            return n * 100 + (25 if t in SAWA else -25), j + 1, "native"
    if t in P.half_hundred and i + 1 < len(toks) and toks[i + 1] in P.hundred:
        return P.half_hundred[t], i + 2, "native"
    if t in P.hundred:  # a bare "sau" = 100
        head, j, lang = 1, i, "native"
    else:
        g = _small(toks, i, P)
        if not g:
            return None
        head, j, lang = g
        if not (j < len(toks) and toks[j] in P.hundred and 1 <= head <= 9):
            return g
    j += 1  # past the hundred word
    if j < len(toks) and toks[j] == "and":
        j += 1
    tail = _small(toks, j, P)
    if tail:
        return head * 100 + tail[0], tail[1], lang
    return head * 100, j, lang


def _number_at(toks, i, pauses, P):
    t = toks[i]
    if t in P.half_more:
        head = _small(toks, i + 1, P)
        if head and 1 <= head[0] <= 9 and head[1] < len(toks) and toks[head[1]] in P.thousand \
                and not pauses & set(range(i + 1, head[1] + 1)):
            return head[0] * 1000 + 500, head[1] + 1, "native"
    if t.isdecimal():
        # ponytail: digit strings over 9 long are not numbers (also keeps int() under Python's
        # 4300-digit limit); every field's range ends far below that anyway.
        return (int(t), i + 1, "digit") if len(t) <= 9 else None
    g = _below_thousand(toks, i, pauses, P)
    if g and g[1] < len(toks) and toks[g[1]] in P.thousand and 1 <= g[0] <= 99:
        rest = _below_thousand(toks, g[1] + 1, pauses, P) if g[1] + 1 < len(toks) else None
        if rest:
            return g[0] * 1000 + rest[0], rest[1], g[2]
        return g[0] * 1000, g[1] + 1, g[2]
    if t in P.thousand:
        return 1000, i + 1, "native"
    return g


def _lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


_FIELD_TO_ROLE = {"batch_no": "batch", "temperature_c": "temperature", "rejects": "reject"}


def _production_aliases(factory_id: str | None, extra_aliases: dict | None = None):
    if factory_id is None and not extra_aliases:
        return [], []
    field_aliases: dict[str, list[str]] = {}
    choice_aliases: dict[str, dict[str, list[str]]] = {}
    if factory_id is not None:
        from ...accuracy import phrases

        loaded = phrases.get_factory_aliases(factory_id, "production")
        for fk, words_list in loaded["field_aliases"].items():
            field_aliases.setdefault(fk, []).extend(words_list)
        for fk, choices in loaded["choice_aliases"].items():
            for cv, words_list in choices.items():
                choice_aliases.setdefault(fk, {}).setdefault(cv, []).extend(words_list)
    if extra_aliases:
        for fk, words_list in (extra_aliases.get("field_aliases") or {}).items():
            field_aliases.setdefault(fk, []).extend(words_list)
        for fk, choices in (extra_aliases.get("choice_aliases") or {}).items():
            for cv, words_list in choices.items():
                choice_aliases.setdefault(fk, {}).setdefault(cv, []).extend(words_list)

    key_phrases = []
    for fk, words_list in field_aliases.items():
        role = _FIELD_TO_ROLE.get(fk)
        if role:
            for ph in words_list:
                toks = tokenize(ph)
                if toks:
                    key_phrases.append((toks, role))
    key_phrases.sort(key=lambda item: len(item[0]), reverse=True)

    machine_phrases = []
    for cv, words_list in (choice_aliases.get("machine") or {}).items():
        for ph in words_list:
            toks = tokenize(ph)
            if toks:
                machine_phrases.append((toks, cv))
    machine_phrases.sort(key=lambda item: len(item[0]), reverse=True)
    return key_phrases, machine_phrases


def _fold(toks, pauses, station, P, key_phrases=(), machine_phrases=()):
    """Tokens -> items: ("NUM", value, lang) | ("KEY", role) | ("MACHINE", type, uncertain) | ("TOK", t)."""
    alias = {norm(a): typ for typ, al in station["machine_aliases"].items() for a in al}
    for typ in station["machine_aliases"]:  # the pack's own spellings of the station's machine types
        alias.update({norm(a): typ for a in P.machines.get(typ, {}).get("aliases", [])})
    by_name = {m["name"]: m for m in station["machines"]}
    known = set(P.small) | set(P.tens) | P.hundred | P.thousand | set(P.half_hundred) | P.half_more | SAWA | PAUNE | FILLER | P.skip | set(alias)
    known = known.union(*P.key.values())
    items, i = [], 0
    while i < len(toks):
        matched_machine = next(((ph, cv) for ph, cv in machine_phrases if toks[i:i + len(ph)] == ph and cv in by_name), None)
        if matched_machine:
            ph, cv = matched_machine
            m = by_name[cv]
            items.append(("MACHINE_EXACT", m["type"], m["number"])); i += len(ph); continue
        matched_key = next(((ph, role) for ph, role in key_phrases if toks[i:i + len(ph)] == ph), None)
        if matched_key:
            ph, role = matched_key
            items.append(("KEY", role)); i += len(ph); continue
        t = toks[i]
        if t in FILLER:
            i += 1; continue
        if t == "no" and i + 1 < len(toks) and toks[i + 1] in P.key["reject"]:
            items.append(("KEY", "any")); i += 1; continue  # "no reject" (but "batch no 5" stays a skipped "no")
        if t in alias:
            items.append(("MACHINE", alias[t], False)); i += 1; continue
        key = next((k for k, ks in P.key.items() if t in ks), None)
        if key:
            items.append(("KEY", key)); i += 1; continue
        n = _number_at(toks, i, pauses, P)
        if n:
            # An unknown hundred tail may be a missed number word. Do not leave a bare
            # hundred available to the spare-number rule ("ek sau xyzzy degree" -> 100).
            end = n[1]
            if toks[end - 1] in P.hundred and end + 1 < len(toks) \
                    and toks[end] not in known and not toks[end].isdecimal() \
                    and toks[end + 1] in P.key["degree"] \
                    and not pauses & {end, end + 1}:
                items.append(("TOK", "unknown_hundred_tail")); i = end + 1; continue
            items.append(("NUM", n[0], n[2])); i = n[1]; continue
        # "open" for "oven": uncertain machine word. Latin only: never match loosely in a script
        # that nobody on the team can check.
        if t not in known and t.isascii() and len(t) >= 4:
            near = [typ for a, typ in alias.items() if a.isascii() and _lev(t, a) <= 1]
            if near:
                items.append(("MACHINE", near[0], True)); i += 1; continue
        if t not in P.skip:
            items.append(("TOK", t))
        i += 1
    return items


def _bind(items, station, filled, expect, unsure=False):
    """PRD 4.5 steps 1-6. Returns (numbers by field, machine heard as (type, number, uncertain) or None)."""
    used, got, machine = set(), {}, None

    def num(j):
        return j if 0 <= j < len(items) and items[j][0] == "NUM" and j not in used else None

    def take(field, j):
        got[field] = items[j][1]
        used.add(j)

    for i, it in enumerate(items):  # 1. batch: BATCH NUM
        if it == ("KEY", "batch") and "batch_no" not in got and (j := num(i + 1)) is not None:
            take("batch_no", j)
    for i, it in enumerate(items):  # 2. machine: MACHINE NUM
        if it[0] == "MACHINE_EXACT":
            machine = (it[1], it[2], False)
            break
        if it[0] == "MACHINE":
            j = num(i + 1)
            if items[i + 2:i + 3] == [("KEY", "degree")]:
                j = None  # "machine 220 degree": a number before a degree word is the temperature, not the machine
            machine = (it[1], items[j][1] if j is not None else None, it[2])
            if j is not None:
                used.add(j)
            break
    for i, it in enumerate(items):  # 3. temperature: NUM DEG, with the "one eighty five" pair rule
        if it == ("KEY", "degree") and "temperature_c" not in got and (j := num(i - 1)) is not None:
            take("temperature_c", j)
            k, v = num(j - 1), items[j]
            if k is not None and items[k][2] == "en" and v[2] == "en" and 1 <= items[k][1] <= 9 \
                    and 10 <= v[1] <= 99:
                got["temperature_c"] += items[k][1] * 100
                used.add(k)
    for i, it in enumerate(items):  # 3b. temperature: TEMP NUM
        if it == ("KEY", "temperature") and "temperature_c" not in got and (j := num(i + 1)) is not None:
            take("temperature_c", j)
    for i, it in enumerate(items):  # 4. rejects: NUM REJ, else REJ NUM, else "reject nahi" / "koi reject"
        if it == ("KEY", "reject") and "rejects" not in got:
            if (j := num(i - 1)) is not None or (j := num(i + 1)) is not None:
                take("rejects", j)
            elif unsure:
                pass  # "pata nahi": not a zero
            elif ("KEY", "none") in items[i + 1:i + 3] and all(x[0] == "KEY" for x in items[i + 1:i + 3]) \
                    or (i > 0 and items[i - 1] in (("KEY", "any"), ("KEY", "none"))):
                got["rejects"] = 0
    left = [i for i in range(len(items)) if num(i) is not None]
    if not unsure and expect == "rejects" and filled.get("rejects") is None and ("KEY", "none") in items \
            and ("KEY", "reject") not in items and all(items[j][1] == 1 for j in left):
        got["rejects"] = 0  # 4b. "koi nahi", "ek bhi nahi" answer "Kitne reject hue?"; "nahi teen" is still 3
    if expect and len(left) == 1:  # 5. follow-up answer
        if expect == "machine" and machine is None and filled.get("machine") is None:
            machine = (station["machines"][0]["type"], items[left[0]][1], False)
        elif expect != "machine" and expect not in got and filled.get(expect) is None:
            take(expect, left[0])
    if not expect and len(left) == 1 and "temperature_c" not in got \
            and filled.get("temperature_c") is None and 50 <= items[left[0]][1] <= 400:
        take("temperature_c", left[0])  # 6. rule L: one spare number, "degree" dropped
    return got, machine


def parse(text, station, prompts=None, draft=None, expect=None, lang="hi",
          factory_id=None, extra_aliases=None):
    """One turn of `/api/parse` (PRD 3.4). Returns the response body as a dict.

    `lang` is a language pack code and must be a known one (the endpoint checks it). `prompts`
    replaces the pack's own prompt templates, key by key, when given."""
    P = PACKS[lang]
    draft = {f: v for f, v in (draft or {}).items() if f in ORDER and v is not None}
    text = text or ""
    fields = {f: None for f in ORDER}
    problems, suggest = [], None
    if _other_script(text, P):  # the station is set to another language: do not guess at the words
        return _result("not_understood", fields, None, None, problems, station, prompts, P, "wrong_language")
    toks, pauses = _tokens(text)
    if not toks and not draft:
        return _result("no_speech", fields, None, None, problems, station, prompts, P)

    key_phrases, machine_phrases = _production_aliases(factory_id, extra_aliases)
    items = _fold(toks, pauses, station, P, key_phrases=key_phrases, machine_phrases=machine_phrases)
    unsure = any(toks[i:i + len(ph)] == ph for ph in P.unsure for i in range(len(toks)))
    got, machine = _bind(items, station, draft, expect, unsure)

    # Validate. A draft comes back from the client, so it is checked like a fresh value.
    values = {f: v for f, v in draft.items() if f != "machine"}
    values.update(got)
    for f, v in values.items():
        lo, hi = RANGES[f]
        if lo <= v <= hi:
            fields[f] = v
        else:
            problems.append({"field": f, "value": v, "reason": "impossible"})
    names = {m["name"] for m in station["machines"]}
    if "machine" in draft:
        if draft["machine"] in names:
            fields["machine"] = draft["machine"]
        else:
            problems.append({"field": "machine", "value": draft["machine"], "reason": "unknown_machine"})
    typ, number, uncertain = machine or (None, None, False)
    if number is not None or uncertain:  # a machine heard in this turn replaces the draft's
        same = [m for m in station["machines"] if m["type"] == typ]
        exact = next((m for m in same if m["number"] == number), None)
        if exact and not uncertain:
            fields["machine"] = exact["name"]
        else:
            # Closest number of the same type, lower on a tie; with no number every machine ties.
            fields["machine"] = None
            target = exact or min(same, key=lambda m: (abs(m["number"] - (number or 0)), m["number"]))
            suggest = {"field": "machine", "value": target["name"]}
            if not exact and number is not None:
                problems.append({"field": "machine", "value": f"{typ} {number}", "reason": "unknown_machine"})

    if not draft and not got and machine is None:
        status, ask = "not_understood", None
    elif suggest:
        status, ask = "confirm_machine", None
    else:
        missing = [f for f in ORDER if fields[f] is None]
        status, ask = ("need_field", missing[0]) if missing else ("complete", None)
    return _result(status, fields, ask, suggest, problems, station, prompts, P)


def _result(status, fields, ask, suggest, problems, station, prompts, P, hint=None):
    limits = station["limits"]
    t, r = fields["temperature_c"], fields["rejects"]
    flags = {
        "temp_out_of_limit": t is not None and not limits["temperature_c"]["min"] <= t <= limits["temperature_c"]["max"],
        "rejects_over_limit": r is not None and r > limits["rejects"]["max"],
    }
    return {"status": status, "fields": fields, "ask": ask, "suggest": suggest, "problems": problems,
            "flags": flags, "hint": hint, "say": _say(hint or status, fields, ask, suggest, station, prompts, P)}


def _say(status, fields, ask, suggest, station, prompts, P):
    """PRD 4.7 and 4.8: `text` is spoken in the language `lang`, `roman` is shown. `hi` is the old
    name of `text` and stays for callers written before the language packs."""
    def local(m):  # the machine's name in the pack's script, for the voice
        kind = P.machines.get(m["type"])
        return f"{kind['name']} {m['number']}" if kind else m["name"]

    names = {m["name"]: local(m) for m in station["machines"]}
    if status == "complete":
        key, values = "readback", dict(fields, machine_local=names[fields["machine"]])
    elif status == "need_field":
        key, values = "ask_" + ask, {"machines": P.join["roman"].join(names),
                                     "machines_local": P.join["text"].join(names.values())}
    elif status == "confirm_machine":
        key, values = "confirm_machine", {"machine": suggest["value"], "machine_local": names[suggest["value"]]}
    else:
        key, values = status, {}
    for k in [k for k in values if k.endswith("_local")]:  # server/domain/prompts.json calls these *_hi
        values[k.replace("_local", "_hi")] = values[k]
    template = (prompts or {}).get(key) or P.prompts[key]
    text = (template.get("text") or template["hi"]).format(**values)
    return {"hi": text, "roman": template["roman"].format(**values), "text": text, "lang": P.locale}


def confirm(text, lang="hi"):
    """PRD 4.4: any no-word wins, then any yes-word, else unclear. An "I don't know" phrase
    ("pata nahi") is unclear whatever else was said: its no-word is not a no, and a row is neither
    saved nor thrown away on an unsure answer. A final "na" right after a yes-word ("haan na",
    "sahi hai na") is a tag meaning "of course", not a no; after a comma or full stop it stays a no."""
    P = PACKS[lang]
    toks, pauses = _tokens(text or "")
    if any(toks[i:i + len(phrase)] == phrase for phrase in P.unsure for i in range(len(toks))):
        return "unclear"
    if toks and toks[-1] in TAG_NA and len(toks) - 1 not in pauses and set(toks[:-1]) & P.yes:
        toks = toks[:-1]
    toks = set(toks)
    if toks & P.no:
        return "no"
    if toks & P.yes:
        return "yes"
    return "unclear"
