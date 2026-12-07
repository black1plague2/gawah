"""Turn what a worker said into the values of a register, without a language model.

The Live model only passes on the worker's exact words. This module finds the numbers (with the same Hindi number
reader the production parser uses), matches field names, units and choices by their spoken_aliases, and decides what
to ask next. It never invents a value: anything it cannot match stays empty and is asked for, one field at a time.
"""
from ..domain import parser
from . import engine
from .template import VOICE_TYPES, FieldDef, RegisterTemplate

MAX_TEXT_ANSWER = 200
NONE_WORDS_EN = {"no"}  # the English "no reject"; "number" and "batch no 5" are dropped by fold()


def fold(toks, pauses, P) -> list[tuple]:
    """Tokens -> items: ("NUM", value) for a number written in digits or words, ("TOK", word) for the rest.
    Filler words (number, ka, hai, ...) are dropped, so "batch number 14" and "batch 14" look the same."""
    items, i = [], 0
    while i < len(toks):
        t = toks[i]
        if t in parser.FILLER:
            i += 1
            continue
        if t == "no" and not (i + 1 < len(toks) and parser._number_at(toks, i + 1, pauses, P)):
            items.append(("TOK", t))  # "no reject": kept; "batch no 14": dropped below
            i += 1
            continue
        n = parser._number_at(toks, i, pauses, P)
        if n:
            items.append(("NUM", n[0]))
            i = n[1]
            continue
        if t not in P.skip:
            items.append(("TOK", t))
        i += 1
    return items


def _phrase(text: str, P) -> tuple:
    toks, pauses = parser._tokens(text)
    return tuple(fold(toks, pauses, P))


def _phrases(words, P) -> list[tuple]:
    return sorted({p for w in words if (p := _phrase(w, P))}, key=len, reverse=True)


def _at(items, i, phrase) -> bool:
    return tuple(items[i:i + len(phrase)]) == phrase


def _find(items, phrases, free) -> tuple[int, int] | None:
    """Index of the first place any phrase appears, longest phrase first, where no item is already taken."""
    for i in range(len(items)):
        for ph in phrases:
            if _at(items, i, ph) and all(free[i:i + len(ph)]):
                return i, len(ph)
    return None


def _is_number_only(phrase) -> bool:
    return all(kind == "NUM" for kind, _ in phrase)


def _merge_aliases(factory_id: str | None, register_id: str, extra_aliases: dict | None = None) -> dict | None:
    if factory_id is None and not extra_aliases:
        return None
    field_aliases: dict[str, list[str]] = {}
    choice_aliases: dict[str, dict[str, list[str]]] = {}
    if factory_id is not None:
        from ..accuracy import phrases

        loaded = phrases.get_factory_aliases(factory_id, register_id)
        for fk, words in loaded["field_aliases"].items():
            field_aliases.setdefault(fk, []).extend(words)
        for fk, choices in loaded["choice_aliases"].items():
            for cv, words in choices.items():
                choice_aliases.setdefault(fk, {}).setdefault(cv, []).extend(words)
    if extra_aliases:
        for fk, words in (extra_aliases.get("field_aliases") or {}).items():
            field_aliases.setdefault(fk, []).extend(words)
        for fk, choices in (extra_aliases.get("choice_aliases") or {}).items():
            for cv, words in choices.items():
                choice_aliases.setdefault(fk, {}).setdefault(cv, []).extend(words)
    return {"field_aliases": field_aliases, "choice_aliases": choice_aliases}


class _Turn:
    """One utterance being bound to fields."""

    def __init__(self, template, station, text, lang, expect, alias_map=None):
        self.P = parser.PACKS[lang]
        self.template, self.station, self.text, self.expect = template, station, text or "", expect
        self.alias_map = alias_map or {}
        toks, pauses = parser._tokens(self.text)
        self.toks = toks
        self.items = fold(toks, pauses, self.P)
        self.free = [True] * len(self.items)
        self.got: dict = {}
        self.unsure = any(toks[i:i + len(ph)] == ph for ph in self.P.unsure for i in range(len(toks)))

    def take(self, i, n=1):
        for k in range(i, i + n):
            self.free[k] = False

    def num_at(self, j):
        return j if 0 <= j < len(self.items) and self.items[j][0] == "NUM" and self.free[j] else None

    def run(self):
        if (f := self.template.field(self.expect)) is not None and f.type == "text":
            answer = self.text.strip()[:MAX_TEXT_ANSWER]
            if answer:
                self.got[f.key] = answer
            return self.got
        self.choices()
        self.units()
        self.aliases()
        self.yes_nos()
        self.follow_up()
        return self.got

    def choices(self):
        choice_extra = (self.alias_map.get("choice_aliases") or {})
        for f in self.template.fields:
            if f.type != "choice":
                continue
            f_extra = choice_extra.get(f.key, {})
            options = []
            for c in engine.choice_options(f, self.station):
                for ph in _phrases([c.value, c.label_en, c.label_hi, *c.spoken_aliases, *f_extra.get(c.value, [])], self.P):
                    if _is_number_only(ph) and self.expect != f.key:
                        continue  # a bare "2" is a choice only as the answer to that very question
                    options.append((ph, c.value))
            options.sort(key=lambda o: len(o[0]), reverse=True)
            for i in range(len(self.items)):
                hit = next(((ph, v) for ph, v in options
                            if _at(self.items, i, ph) and all(self.free[i:i + len(ph)])), None)
                if hit is not None:
                    self.got[f.key] = hit[1]
                    self.take(i, len(hit[0]))
                    break

    def units(self):
        """A number said before its unit word: "180 degree"."""
        for f in self.template.fields:
            if f.type != "number" or f.key in self.got:
                continue
            for ph in _phrases(f.spoken_units, self.P):
                for i in range(len(self.items)):
                    if _at(self.items, i, ph) and all(self.free[i:i + len(ph)]) and (j := self.num_at(i - 1)) is not None:
                        self.got[f.key] = self.items[j][1]
                        self.take(j)
                        self.take(i, len(ph))
                        break
                if f.key in self.got:
                    break

    def aliases(self):
        """A number next to the field's name: "batch 14", "3 reject", "reject 3". Left to right."""
        field_extra = (self.alias_map.get("field_aliases") or {})
        table = [(f, _phrases([*f.spoken_aliases, *field_extra.get(f.key, [])], self.P))
                 for f in self.template.fields if f.type == "number"]
        for i in range(len(self.items)):
            for f, phrases in table:
                if f.key in self.got:
                    continue
                for ph in phrases:
                    if not (_at(self.items, i, ph) and all(self.free[i:i + len(ph)])):
                        continue
                    end = i + len(ph)
                    j = self.num_at(end)
                    if j is None:
                        j = self.num_at(i - 1)
                    if j is not None:
                        self.got[f.key] = self.items[j][1]
                        self.take(j)
                    elif self.zero_word_near(f, i, end):
                        self.got[f.key] = 0
                    else:
                        continue
                    self.take(i, len(ph))
                    break

    def zero_word_near(self, f: FieldDef, start, end) -> bool:
        """"koi reject nahi", "reject nahi", "no reject": none of them, only for a field where zero makes sense."""
        if self.unsure or (f.min is not None and f.min > 0) or (f.max is not None and f.max < 0):
            return False
        none = self.P.key["none"] | NONE_WORDS_EN
        after = [t for kind, t in self.items[end:end + 2] if kind == "TOK"]
        before = [t for kind, t in self.items[max(0, start - 2):start] if kind == "TOK"]
        return any(t in none for t in after) or any(t in self.P.key["any"] or t in none for t in before)

    def yes_nos(self):
        yes, no = self.P.yes, self.P.no
        for f in self.template.fields:
            if f.type != "yes_no" or f.key in self.got:
                continue
            words = [(i, t) for i, (kind, t) in enumerate(self.items) if kind == "TOK" and (t in yes or t in no)]
            if not words:
                continue
            start = None
            if self.expect == f.key:
                start = 0
            else:
                field_extra = (self.alias_map.get("field_aliases") or {})
                for ph in _phrases([*f.spoken_aliases, *field_extra.get(f.key, [])], self.P):
                    hit = _find(self.items, [ph], self.free)
                    if hit:
                        start = hit[0] + hit[1]
                        self.take(*hit)
                        break
            if start is None:
                continue
            nearby = [t for i, t in words if start <= i <= start + 3]
            if nearby:
                self.got[f.key] = nearby[0] in yes and nearby[0] not in no

    def follow_up(self):
        """The answer to the question just asked: one spare number, or "nahi" for none."""
        f = self.template.field(self.expect) if self.expect else None
        if f is None or f.type != "number" or f.key in self.got:
            return
        spare = [i for i in range(len(self.items)) if self.num_at(i) is not None]
        if len(spare) == 1:
            self.got[f.key] = self.items[spare[0]][1]
        elif not spare and not self.unsure and (f.min is None or f.min <= 0):
            none = self.P.key["none"] | NONE_WORDS_EN
            tokens = [t for kind, t in self.items if kind == "TOK"]
            if tokens and all(t in none or t in self.P.key["any"] for t in tokens):
                self.got[f.key] = 0


def parse(template: RegisterTemplate, station: dict | None, text: str, draft: dict | None = None,
          expect: str | None = None, lang: str = "hi", attachments: dict | None = None,
          factory_id: str | None = None, extra_aliases: dict | None = None) -> dict:
    """One turn. `draft` is the values so far. Returns the draft the Live tools keep and read back:
    {status, values, ask, problems, flags, review, say, hint}."""
    P = parser.PACKS[lang]
    alias_map = _merge_aliases(factory_id, template.id, extra_aliases)
    turn = _Turn(template, station, text, lang, expect, alias_map=alias_map)
    if parser._other_script(text or "", P):
        return _result(template, station, "not_understood", {}, None, [], P, "wrong_language")
    previous = {k: v for k, v in (draft or {}).items() if template.field(k) is not None and v is not None}
    heard = turn.run()
    merged = {**previous, **heard, **{k: v for k, v in (attachments or {}).items() if template.field(k)}}
    values, problems = {}, []
    for key, raw in merged.items():
        value, error = engine.check_value(template.field(key), raw, station)
        if error:
            problems.append({"field": key, "value": raw,
                             "reason": "impossible" if error["reason"] == "out_of_range" else error["reason"]})
        elif value is not None:
            values[key] = value
    values = {f.key: values[f.key] for f in template.fields if f.key in values}  # template order
    if not turn.toks and not previous:
        return _result(template, station, "no_speech", values, None, problems, P)
    if not heard and not previous:
        return _result(template, station, "not_understood", values, None, problems, P)
    missing = [f for f in template.fields if f.required and f.key not in values]
    spoken = [f for f in missing if f.type in VOICE_TYPES]
    if spoken:
        return _result(template, station, "need_field", values, spoken[0].key, problems, P)
    if missing:  # only a photo or a QR code is left: the camera fills those, not the voice
        return _result(template, station, "need_attachment", values, missing[0].key, problems, P)
    return _result(template, station, "complete", values, None, problems, P)


def _result(template, station, status, values, ask, problems, P, hint=None) -> dict:
    fired = engine.fired_rules(template, values)
    say = _say(template, station, status, values, ask, P, hint)
    return {"status": status, "values": values, "ask": ask, "problems": problems, "hint": hint,
            "flags": {r.id: r in fired for r in template.rules},
            "review": engine.entry_status(fired) == "needs_review", "say": say}


def _name(f: FieldDef, hindi: bool) -> str:
    return (f.label_hi or f.label_en) if hindi else f.label_en


def _value_text(f: FieldDef, value, station, hindi: bool) -> str:
    if f.type == "number":
        unit = (f.unit_hi or f.unit) if hindi else f.unit
        return f"{value:g}" + (f" {unit}" if unit else "")
    if f.type == "yes_no":
        return ("हाँ" if value else "नहीं") if hindi else ("yes" if value else "no")
    if f.type == "choice":
        c = next((c for c in engine.choice_options(f, station) if c.value == value), None)
        return ((c.label_hi or c.label_en or value) if hindi else (c.label_en or value)) if c else str(value)
    return "फोटो" if f.type == "photo" and hindi else str(value)


def _ask(f: FieldDef, station, hindi: bool) -> str:
    name = _name(f, hindi)
    if f.type == "yes_no":
        return f"{name}? हाँ या नहीं?" if hindi else f"{name}? Yes or no?"
    if f.type == "choice":
        options = [c.label_hi or c.label_en or c.value if hindi else c.label_en or c.value
                   for c in engine.choice_options(f, station)]
        listed = (": " + ", ".join(options)) if 0 < len(options) <= 6 else ""
        return f"{name} बताइए{listed}?" if hindi else f"Tell me the {name}{listed}?"
    if f.type in ("photo", "qr"):
        return f"{name} की फोटो खींचिए।" if hindi else f"Take the {name} photo."
    return f"{name} बताइए?" if hindi else f"Tell me the {name}?"


def _say(template, station, status, values, ask, P, hint) -> dict:
    if hint == "wrong_language":
        hi, roman = "यह भाषा स्टेशन की भाषा से अलग है।", "Yeh bhasha station ki bhasha se alag hai."
    elif status == "no_speech":
        hi, roman = "कुछ सुनाई नहीं दिया। फिर से बोलिए।", "Kuch sunai nahi diya. Phir se boliye."
    elif status == "not_understood":
        hi, roman = "समझ नहीं आया। फिर से बोलिए।", "Samajh nahi aaya. Phir se boliye."
    elif ask:
        f = template.field(ask)
        hi, roman = _ask(f, station, True), _ask(f, station, False)
    else:
        parts = [f for f in template.fields if f.key in values]
        hi = ", ".join(f"{_name(f, True)} {_value_text(f, values[f.key], station, True)}" for f in parts) + "। सही है?"
        roman = ", ".join(f"{_name(f, False)} {_value_text(f, values[f.key], station, False)}" for f in parts) \
            + ". Sahi hai?"
    return {"hi": hi, "roman": roman, "text": hi, "lang": P.locale}


def vocabulary(template: RegisterTemplate, station: dict | None,
               factory_id: str | None = None, extra_aliases: dict | None = None) -> list[str]:
    """Words the speech recogniser should expect: field names, units and choices."""
    alias_map = _merge_aliases(factory_id, template.id, extra_aliases) or {}
    field_extra = alias_map.get("field_aliases") or {}
    choice_extra = alias_map.get("choice_aliases") or {}
    words = []
    for f in template.fields:
        words += [f.label_en, f.label_hi, *f.spoken_aliases, *field_extra.get(f.key, []), *f.spoken_units]
        f_choice_extra = choice_extra.get(f.key, {})
        for c in engine.choice_options(f, station):
            words += [c.value, c.label_en, c.label_hi, *c.spoken_aliases, *f_choice_extra.get(c.value, [])]
    return [w for w in dict.fromkeys(words) if w]


def instruction_block(template: RegisterTemplate, station: dict | None) -> str:
    """The part of the Live prompt that describes this station's register."""
    lines = [f"This station keeps the register \"{template.name_en}\" ({template.name_hi or template.name_en}), "
             f"version {template.version}. Its fields:"]
    for f in template.fields:
        bits = [f"`{f.key}` - {f.label_en}" + (f" / {f.label_hi}" if f.label_hi else ""), f.type]
        if f.unit:
            bits.append(f"unit {f.unit}")
        if f.min is not None or f.max is not None:
            bits.append(f"allowed {'' if f.min is None else f'{f.min:g}'} to {'' if f.max is None else f'{f.max:g}'}")
        if f.type == "choice":
            bits.append("one of " + ", ".join(c.value for c in engine.choice_options(f, station)))
        bits.append("required" if f.required else "optional")
        if f.type not in VOICE_TYPES:
            bits.append("not spoken: the worker uses the camera")
        lines.append("- " + "; ".join(bits))
    return "\n".join(lines)
