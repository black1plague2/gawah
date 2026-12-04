"""Parse a downtime draft using station aliases and the existing number parser."""
from . import PACKS, _number_at, _tokens, norm, tokenize

ORDER = ("machine", "minutes", "reason_code")
MINUTES = {norm(w) for w in ("minute", "minutes", "min", "मिनट")}
HOURS = {norm(w) for w in ("hour", "hours", "hr", "ghanta", "ghante", "घंटा", "घंटे")}
HALF = {norm(w) for w in ("aadha", "adha", "half", "आधा", "आधी")}


def parse(text, station, draft=None, expect=None, lang="hi"):
    """Return status, fields and the next missing field, accepting follow-up drafts."""
    pack = PACKS[lang]
    tokens, pauses = _tokens(text or "")
    fields = {key: (draft or {}).get(key) for key in ORDER}
    machines = {m["name"] for m in station["machines"]}
    reasons = {r["code"] for r in station["downtime_reasons"]}
    if fields["machine"] not in machines:
        fields["machine"] = None
    if not isinstance(fields["minutes"], int) or isinstance(fields["minutes"], bool) or not 1 <= fields["minutes"] <= 1440:
        fields["minutes"] = None
    if fields["reason_code"] not in reasons:
        fields["reason_code"] = None

    aliases = {norm(alias): typ for typ, names in station["machine_aliases"].items() for alias in names}
    for typ in station["machine_aliases"]:
        aliases.update({norm(alias): typ for alias in pack.machines.get(typ, {}).get("aliases", [])})
    machine_span = set()
    for i, token in enumerate(tokens):
        if token in aliases and i + 1 < len(tokens):
            number = _number_at(tokens, i + 1, pauses, pack)
            if number:
                machine_span.update(range(i + 1, number[1]))
                match = next((m["name"] for m in station["machines"]
                              if m["type"] == aliases[token] and m["number"] == number[0]), None)
                fields["machine"] = match
                break

    matches = []
    for reason in station["downtime_reasons"]:
        for alias in reason["aliases"]:
            phrase = tokenize(alias)
            for i in range(len(tokens) - len(phrase) + 1):
                if phrase and tokens[i:i + len(phrase)] == phrase:
                    matches.append((len(phrase), i, reason["code"]))
    if matches:
        matches.sort(key=lambda item: (-item[0], item[1]))
        fields["reason_code"] = matches[0][2]

    numbers = []
    i = 0
    while i < len(tokens):
        if i in machine_span:
            i += 1
            continue
        number = _number_at(tokens, i, pauses, pack)
        if number:
            numbers.append((i, number[1], number[0]))
            i = number[1]
        else:
            i += 1
    duration = None
    for i, token in enumerate(tokens):
        if token in HOURS and i and tokens[i - 1] in HALF:
            duration = 30
            break
        if token in MINUTES | HOURS:
            candidate = next((n for n in numbers if n[1] == i), None)
            if candidate:
                duration = candidate[2] * (60 if token in HOURS else 1)
                break
    if duration is None and expect == "minutes" and len(numbers) == 1:
        duration = numbers[0][2]
    if duration is not None:
        fields["minutes"] = duration if 1 <= duration <= 1440 else None
    if expect == "machine" and not fields["machine"] and len(numbers) == 1:
        number = numbers[0][2]
        matching = [m["name"] for m in station["machines"] if m["number"] == number]
        if len(matching) == 1:
            fields["machine"] = matching[0]
    ask = next((key for key in ORDER if fields[key] is None), None)
    return {"status": "need_field" if ask else "complete", "fields": fields, "ask": ask}
