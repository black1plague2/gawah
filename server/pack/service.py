"""Preview, apply and export of a factory pack.

`analyse` reads the factory and the pack and writes nothing. `apply` runs the same analysis, then adds or updates through the
existing stores (registers, stations, accounts, phrases, consent). It never deletes. Applying a pack twice changes nothing
the second time. The stores commit one by one, so a failure part-way leaves what was already added; applying again finishes it.
"""
import secrets
from dataclasses import dataclass, field

from pydantic import ValidationError

from ..api import routes_branding as branding
from ..accuracy import consent, phrases
from ..auth import passwords
from ..auth.routes import EMAIL_RE
from ..registers import builtin, store
from ..registers.template import RegisterTemplate
from ..store import accounts
from .build import Issue, build_register, pydantic_issues
from .schema import PACK_VERSION, FactoryPack


@dataclass
class Analysis:
    pack: FactoryPack | None = None
    issues: list[Issue] = field(default_factory=list)
    warnings: list[Issue] = field(default_factory=list)
    templates: dict[str, RegisterTemplate] = field(default_factory=dict)
    plan: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.issues


def _same_template(a: RegisterTemplate, b: RegisterTemplate) -> bool:
    return store.canonical(a.model_dump(mode="json", exclude={"version"})) == store.canonical(b.model_dump(mode="json", exclude={"version"}))


def _machines(station_name: str, name_hi: str, machines: list[dict]) -> list[dict]:
    """Same default the station store applies: a station with no machines is its own single machine."""
    return machines or [{"name": station_name, "name_hi": name_hi}]


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def analyse(factory_id: str, raw: dict) -> Analysis:
    out = Analysis()
    try:
        pack = FactoryPack.model_validate(raw)
    except ValidationError as exc:
        out.issues = pydantic_issues(exc)
        return out
    out.pack = pack
    issues, warnings = out.issues, out.warnings
    if pack.pack_version != PACK_VERSION:
        issues.append(Issue("pack_version", f"This server reads pack_version {PACK_VERSION}, the file says {pack.pack_version}.",
                            f"यह सर्वर pack_version {PACK_VERSION} पढ़ता है, फ़ाइल में {pack.pack_version} है।"))

    # ---- registers ----
    plan_registers, seen, failed = [], set(), set()
    for i, reg in enumerate(pack.registers):
        at = f"registers[{i}]"
        if reg.id in seen:
            issues.append(Issue(f"{at}.id", f"Register id '{reg.id}' appears twice.", f"रजिस्टर id '{reg.id}' दो बार है।"))
            continue
        seen.add(reg.id)
        tpl, problems = build_register(reg, at)
        issues.extend(problems)
        if tpl is None:
            failed.add(reg.id)  # its own errors are enough: do not add noise from stations and words that use it
            continue
        existing = store.get_register(factory_id, reg.id)
        if existing is None:
            action, version = "create", 1
        elif _same_template(existing, tpl):
            action, version = "unchanged", existing.version
        else:
            action, version = "update", existing.version + 1
        out.templates[reg.id] = tpl
        plan_registers.append({"id": reg.id, "name_en": tpl.name_en, "name_hi": tpl.name_hi, "action": action, "version": version})

    def known_register(register_id: str) -> RegisterTemplate | None:
        return out.templates.get(register_id) or store.get_register(factory_id, register_id)

    # ---- stations ----
    plan_stations, seen_st, pack_machines = [], set(), {}
    for i, st in enumerate(pack.stations):
        at = f"stations[{i}]"
        if st.id in seen_st:
            issues.append(Issue(f"{at}.id", f"Station id '{st.id}' appears twice.", f"स्टेशन id '{st.id}' दो बार है।"))
            continue
        seen_st.add(st.id)
        for j, rid in enumerate(st.registers):
            if rid not in out.templates and rid not in failed and store.get_register(factory_id, rid) is None:
                issues.append(Issue(f"{at}.registers[{j}]", f"Register '{rid}' is not in this pack and not in your factory.",
                                    f"रजिस्टर '{rid}' न इस पैक में है, न आपके कारखाने में।"))
        machines = [m.model_dump() for m in st.machines]
        for rid in st.registers:
            pack_machines.setdefault(rid, set()).update(m["name"] for m in _machines(st.name, st.name_hi, machines))
        found = store.get_station(factory_id, st.id)
        if found is None:
            action = "create"
        elif (found["name"], found["name_hi"], found["machines"], found["register_ids"]) == (
                st.name, st.name_hi, _machines(st.name, st.name_hi, machines), st.registers):
            action = "unchanged"
        else:
            action = "kept"
            warnings.append(Issue(at, f"Station '{st.id}' already exists with different details. It is left as it is; edit it in Setup.",
                                  f"स्टेशन '{st.id}' पहले से अलग जानकारी के साथ है। उसे वैसा ही रखा गया है; सेटअप में बदलें।"))
        plan_stations.append({"id": st.id, "name": st.name, "action": action})
    new_stations = sum(1 for s in plan_stations if s["action"] == "create")
    if new_stations and len([s for s in store.list_stations(factory_id) if not s.get("legacy")]) + new_stations > store.MAX_STATIONS:
        issues.append(Issue("stations", f"A factory can have at most {store.MAX_STATIONS} stations.",
                            f"एक कारखाने में अधिकतम {store.MAX_STATIONS} स्टेशन हो सकते हैं।"))

    # ---- people ----
    users = accounts.list_users(factory_id)
    plan_people, seen_workers, seen_emails = [], set(), set()
    for i, person in enumerate(pack.people):
        at = f"people[{i}]"
        action = "create"
        if person.role == "worker":
            key = _norm(person.name)
            if key in seen_workers:
                issues.append(Issue(f"{at}.name", f"Worker '{person.name}' appears twice. Add a surname or initial.",
                                    f"कर्मचारी '{person.name}' दो बार है। उपनाम या अक्षर जोड़ें।"))
                continue
            seen_workers.add(key)
            if person.email:
                issues.append(Issue(f"{at}.email", "Workers sign in with a PIN, not an email. Remove this key.",
                                    "कर्मचारी PIN से आते हैं, ईमेल से नहीं। यह खाना हटाएँ।"))
            if any(u["role"] == "worker" and _norm(u["name"]) == key for u in users):
                action = "exists"
        else:
            email = (person.email or "").lower()
            if not email or len(email) > 254 or not EMAIL_RE.match(email):
                issues.append(Issue(f"{at}.email", f"Supervisor '{person.name}' needs a valid email.",
                                    f"सुपरवाइज़र '{person.name}' के लिए सही ईमेल चाहिए।"))
                continue
            if email in seen_emails:
                issues.append(Issue(f"{at}.email", f"Email {email} appears twice.", f"ईमेल {email} दो बार है।"))
                continue
            seen_emails.add(email)
            found = accounts.get_user_by_email(email)
            if found and found["factory_id"] == factory_id and found["role"] == "supervisor":
                action = "exists"
            elif found:  # an email belongs to one account in the whole system, so a copied pilot cannot reuse it
                warnings.append(Issue(f"{at}.email", f"{person.name}: the email {email} already has an account elsewhere. This person is skipped; add them by hand on the Team page.",
                                      f"{person.name}: ईमेल {email} का खाता कहीं और है। इन्हें छोड़ा गया; टीम पेज पर हाथ से जोड़ें।"))
                action = "skipped"
        plan_people.append({"role": person.role, "name": person.name, "action": action})

    # ---- vocabulary ----
    have = {(a["register_id"], a["field_key"], a["choice_value"], a["phrase"]) for a in phrases.list_factory_aliases(factory_id)}
    new_words = old_words = 0
    for i, word in enumerate(pack.vocabulary):
        at = f"vocabulary[{i}]"
        if word.register in failed:
            continue
        tpl = known_register(word.register)
        if tpl is None:
            issues.append(Issue(f"{at}.register", f"Register '{word.register}' is not in this pack and not in your factory.",
                                f"रजिस्टर '{word.register}' न इस पैक में है, न आपके कारखाने में।"))
            continue
        fdef = tpl.field(word.field)
        if fdef is None:
            issues.append(Issue(f"{at}.field", f"Register '{word.register}' has no field '{word.field}'.",
                                f"रजिस्टर '{word.register}' में '{word.field}' खाना नहीं है।"))
            continue
        if fdef.type != "choice" and word.value:
            issues.append(Issue(f"{at}.value", f"'{word.field}' is not a choice field, so leave value empty.",
                                f"'{word.field}' चुनाव वाला खाना नहीं है, इसलिए value खाली रखें।"))
            continue
        if fdef.type == "choice":
            if not word.value:
                issues.append(Issue(f"{at}.value", f"'{word.field}' is a choice field: say which choice this phrase means.",
                                    f"'{word.field}' चुनाव वाला खाना है: बताएँ यह शब्द किस विकल्प के लिए है।"))
                continue
            if fdef.choices and word.value not in {c.value for c in fdef.choices}:
                issues.append(Issue(f"{at}.value", f"'{word.value}' is not one of the choices of '{word.field}'.",
                                    f"'{word.value}' '{word.field}' के विकल्पों में नहीं है।"))
                continue
            if fdef.choices_from == "station_machines":
                names = set(pack_machines.get(word.register, ()))
                for s in store.list_stations(factory_id):
                    if word.register in s["register_ids"]:
                        names.update(m["name"] for m in s["machines"])
                if word.value not in names:
                    issues.append(Issue(f"{at}.value", f"No station of '{word.register}' has a machine called '{word.value}'.",
                                        f"'{word.register}' के किसी स्टेशन में '{word.value}' नाम की मशीन नहीं है।"))
                    continue
        if (word.register, word.field, word.value, word.phrase) in have:
            old_words += 1
        else:
            new_words += 1

    # ---- settings and factory ----
    settings_plan = []
    current = consent.get_consent(factory_id)
    s = pack.settings
    if s.audio_consent is not None and s.audio_consent != current["enabled"]:
        if s.audio_consent:
            settings_plan.append({"key": "audio_consent", "action": "turn_on"})
        else:
            settings_plan.append({"key": "audio_consent", "action": "kept"})
            warnings.append(Issue("settings.audio_consent", "Audio recording is on and this pack says off. It is left on, because turning it off deletes saved clips. Turn it off on the Accuracy page.",
                                  "ऑडियो रिकॉर्डिंग चालू है और पैक में बंद लिखा है। इसे चालू ही रखा गया है क्योंकि बंद करने से रिकॉर्डिंग मिट जाती हैं। Accuracy पेज पर बंद करें।"))
    if s.retention_days is not None and s.retention_days != current["retention_days"]:
        settings_plan.append({"key": "retention_days", "action": "change"})
    factory = accounts.get_factory(factory_id) or {}
    rename = pack.factory.name != factory.get("name")

    out.plan = {
        "factory": {"name": pack.factory.name, "action": "rename" if rename else "unchanged"},
        "registers": plan_registers, "stations": plan_stations, "people": plan_people,
        "vocabulary": {"new": new_words, "existing": old_words}, "settings": settings_plan,
    }
    return out


def _new_pin(used: set[str]) -> str:
    while True:
        pin = f"{secrets.randbelow(10000):04d}"
        if pin not in used and passwords.pin_problem(pin) is None:
            used.add(pin)
            return pin


def apply(factory_id: str, raw: dict, *, agreed_by: str = "owner") -> tuple[Analysis, list[dict]]:
    """Returns the analysis (with `plan` now describing what was done) and the one-time credentials."""
    a = analyse(factory_id, raw)
    credentials: list[dict] = []
    if not a.ok:
        return a, credentials
    pack, plan = a.pack, a.plan

    if plan["factory"]["action"] == "rename":
        accounts.rename_factory(factory_id, pack.factory.name)
    # The Hindi name is the factory's branding name (shown on QR stickers and the worker header).
    hindi = " ".join((pack.factory.name_hi or "").split())[:80]
    if hindi and branding.read_brand(factory_id)["name_hi"] != hindi and branding.FACTORY_ID.match(factory_id):
        branding.write_brand(factory_id, {**branding.read_brand(factory_id), "name_hi": hindi})

    for item in plan["registers"]:
        if item["action"] != "unchanged":
            saved = store.save_register(factory_id, a.templates[item["id"]])
            item["version"] = saved.version

    by_id = {st.id: st for st in pack.stations}
    for item in plan["stations"]:
        if item["action"] == "create":
            st = by_id[item["id"]]
            store.create_station(factory_id, {"id": st.id, "name": st.name, "name_hi": st.name_hi,
                                              "machines": [m.model_dump() for m in st.machines], "register_ids": st.registers})

    used_pins: set[str] = set()
    people = {(p.role, p.name): p for p in pack.people}
    for item in plan["people"]:
        if item["action"] != "create":
            continue
        person = people[(item["role"], item["name"])]
        try:
            if person.role == "worker":
                pin = _new_pin(used_pins)
                accounts.create_user(factory_id, "worker", person.name, pin_hash=passwords.hash_secret(pin))
                credentials.append({"role": "worker", "name": person.name, "pin": pin})
            else:
                temp = secrets.token_urlsafe(9)
                accounts.create_user(factory_id, "supervisor", person.name, email=person.email.lower(),
                                     password_hash=passwords.hash_secret(temp))
                credentials.append({"role": "supervisor", "name": person.name, "email": person.email.lower(), "password": temp})
        except (ValueError, accounts.EmailTaken):  # made by someone else a moment ago: leave them alone
            item["action"] = "exists"

    added = skipped = 0
    for word in pack.vocabulary:
        tpl = store.get_register(factory_id, word.register)
        try:
            if tpl and tpl.field(word.field) and _alias_ok(factory_id, tpl, word):
                added += phrases.add_factory_alias(factory_id, word.register, word.field, word.value, word.phrase, agreed_by)
            else:
                skipped += 1
        except phrases.PhraseError:
            skipped += 1
    plan["vocabulary"] = {"new": added, "existing": plan["vocabulary"]["existing"], "skipped": skipped}
    if skipped:
        a.warnings.append(Issue("vocabulary", f"{skipped} phrase(s) were skipped because the same words already mean something else.",
                                f"{skipped} शब्द छोड़े गए क्योंकि वही शब्द पहले से किसी और चीज़ के लिए हैं।"))

    changes = {i["key"]: i["action"] for i in plan["settings"]}
    if changes.get("audio_consent") == "turn_on" or "retention_days" in changes:
        now = consent.get_consent(factory_id)
        enabled = True if changes.get("audio_consent") == "turn_on" else now["enabled"]
        days = pack.settings.retention_days or now["retention_days"]
        consent.set_consent(factory_id, enabled=enabled, retention_days=days, agreed_by=agreed_by or "owner")
    return a, credentials


def _alias_ok(factory_id: str, tpl: RegisterTemplate, word) -> bool:
    phrases._check_alias_conflict(factory_id, tpl, word.field, bool(word.value), word.value, word.phrase)
    return True


def export_pack(factory_id: str) -> dict:
    """The factory as a pack. No PINs, passwords or hashes: people are names (and supervisor emails) only."""
    factory = accounts.get_factory(factory_id) or {"name": "Factory"}
    registers = [{"id": t.id, "template": t.model_dump(mode="json", exclude={"version"})}
                 for t in store.list_registers(factory_id) if t.id not in builtin.BUILTIN]
    stations = [{"id": s["id"], "name": s["name"], "name_hi": s["name_hi"],
                 "machines": [{"name": m["name"], "name_hi": m.get("name_hi", "")} for m in s["machines"]],
                 "registers": s["register_ids"]}
                for s in store.list_stations(factory_id) if not s.get("legacy")]
    people = []
    for u in accounts.list_users(factory_id):
        if u["role"] == "owner" or not u["active"]:
            continue
        people.append({"role": u["role"], "name": u["name"], **({"email": u["email"]} if u["role"] == "supervisor" else {})})
    vocabulary = [{"register": a["register_id"], "field": a["field_key"], "value": a["choice_value"], "phrase": a["phrase"]}
                  for a in phrases.list_factory_aliases(factory_id)]
    current = consent.get_consent(factory_id)
    return {"pack_version": PACK_VERSION, "factory": {"name": factory["name"], "name_hi": branding.read_brand(factory_id)["name_hi"], "shifts": []},
            "registers": registers, "stations": stations, "people": people, "vocabulary": vocabulary,
            "settings": {"audio_consent": current["enabled"], "retention_days": current["retention_days"]}}
