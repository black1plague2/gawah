"""Learned phrase detection (>= 2 corrections) and human-approved spoken_alias publishing."""
import copy
from typing import Any

from ..domain import parser
from ..registers import builtin, engine, store as register_store
from ..registers.template import MAX_ALIASES, RegisterTemplate
from ..store import db

SUGGEST_THRESHOLD = 2
MAX_PHRASE_LEN = 40


class PhraseError(ValueError):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def _norm_phrase(text: str) -> str:
    return " ".join((text or "").strip().lower().split())[:MAX_PHRASE_LEN]


def _row_to_dict(row: dict) -> dict[str, Any]:
    return {
        "id": row["id"],
        "factory_id": row["factory_id"],
        "register_id": row["register_id"],
        "field_key": row["field_key"],
        "phrase": row["phrase"],
        "target_value": row["target_value"],
        "occurrences": int(row["occurrences"]),
        "status": row["status"],
        "reviewed_by": row["reviewed_by"],
        "reviewed_at": row["reviewed_at"],
        "applied_version": row["applied_version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def get_factory_aliases(factory_id: str, register_id: str) -> dict[str, Any]:
    """Return approved per-factory aliases for `register_id`: field_aliases and choice_aliases."""
    rows = db.query(
        "SELECT field_key, choice_value, phrase FROM factory_aliases "
        "WHERE factory_id = ? AND register_id = ? ORDER BY id",
        (factory_id, register_id),
    )
    field_aliases: dict[str, list[str]] = {}
    choice_aliases: dict[str, dict[str, list[str]]] = {}
    for row in rows:
        fk = row["field_key"]
        cv = row["choice_value"]
        ph = row["phrase"]
        if cv:
            choice_aliases.setdefault(fk, {}).setdefault(cv, []).append(ph)
        else:
            field_aliases.setdefault(fk, []).append(ph)
    return {"field_aliases": field_aliases, "choice_aliases": choice_aliases}


def list_factory_aliases(factory_id: str) -> list[dict[str, Any]]:
    """Every approved alias of the factory, oldest first (used by the factory pack export)."""
    return db.query(
        "SELECT register_id, field_key, choice_value, phrase FROM factory_aliases WHERE factory_id = ? ORDER BY id",
        (factory_id,),
    )


def add_factory_alias(
    factory_id: str, register_id: str, field_key: str, choice_value: str, phrase: str, approved_by: str
) -> bool:
    """Store one approved alias. True when it is new, False when the factory already had it. Never changes a register."""
    found = db.query(
        "SELECT id FROM factory_aliases WHERE factory_id = ? AND register_id = ? AND field_key = ? "
        "AND choice_value = ? AND phrase = ?",
        (factory_id, register_id, field_key, choice_value, phrase),
    )
    if found:
        return False
    db.query(
        "INSERT INTO factory_aliases (factory_id, register_id, field_key, choice_value, phrase, approved_by, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
        (factory_id, register_id, field_key, choice_value, phrase, approved_by, db.iso(db.now())),
    )
    return True


def _known_tokens(template: RegisterTemplate, station: dict | None, P) -> set[str]:
    known: set[str] = (
        set(P.small)
        | set(P.tens)
        | P.hundred
        | P.thousand
        | set(P.half_hundred)
        | P.half_more
        | parser.SAWA
        | parser.PAUNE
        | parser.FILLER
        | P.skip
        | P.yes
        | P.no
    )
    for ks in P.key.values():
        known |= ks
    for f in template.fields:
        for w in [*f.spoken_aliases, *f.spoken_units]:
            known.update(parser.tokenize(w))
        for c in engine.choice_options(f, station):
            for w in [c.value, c.label_en, c.label_hi, *c.spoken_aliases]:
                known.update(parser.tokenize(w))
    if station:
        for al in (station.get("machine_aliases") or {}).values():
            for w in al:
                known.update(parser.tokenize(w))
        for m in station.get("machines") or []:
            known.update(parser.tokenize(m.get("name", "")))
            known.update(parser.tokenize(m.get("name_hi", "")))
    return known


def _fold_items(text: str, P) -> list[tuple[str, Any]]:
    toks, pauses = parser._tokens(text or "")
    items: list[tuple[str, Any]] = []
    i = 0
    while i < len(toks):
        t = toks[i]
        if t in parser.FILLER:
            i += 1
            continue
        if t == "no" and not (i + 1 < len(toks) and parser._number_at(toks, i + 1, pauses, P)):
            items.append(("TOK", t))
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


def extract_candidates(
    template: RegisterTemplate,
    station: dict | None,
    transcript: str,
    changed_fields: list[dict],
    final_values: dict,
    lang: str = "hi",
) -> list[tuple[str, str, str]]:
    """Infer (field_key, phrase, target_value) candidates from a corrected voice transcript."""
    if not transcript or not changed_fields:
        return []
    P = parser.PACKS.get(lang, parser.PACKS["hi"])
    items = _fold_items(transcript, P)
    if not items:
        return []
    known = _known_tokens(template, station, P)
    unknown_idx = [i for i, (kind, val) in enumerate(items) if kind == "TOK" and val not in known]
    if not unknown_idx:
        return []

    results: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str, str]] = set()

    def add(fk: str, ph: str, tv: str):
        cleaned = _norm_phrase(ph)
        if not cleaned or cleaned.isdigit():
            return
        item = (fk, cleaned, tv)
        if item not in seen:
            seen.add(item)
            results.append(item)

    changed_keys = [d["field"] for d in changed_fields]
    for fk in changed_keys:
        f = template.field(fk)
        if f is None or f.type in ("photo", "qr", "text"):
            continue
        val = final_values.get(fk)
        if val is None:
            continue
        if f.type == "number":
            matched_num_indices = [i for i, (k, v) in enumerate(items) if k == "NUM" and v == val]
            for ni in matched_num_indices:
                for adj in (ni - 1, ni + 1):
                    if adj in unknown_idx:
                        add(fk, str(items[adj][1]), fk)
            if not matched_num_indices and val == 0:
                none_words = P.key["none"] | {"no"}
                for i, (k, v) in enumerate(items):
                    if k == "TOK" and v in none_words:
                        for adj in (i - 1, i + 1):
                            if adj in unknown_idx:
                                add(fk, str(items[adj][1]), fk)
            if len(changed_keys) == 1 and len(unknown_idx) == 1 and not any(r[0] == fk for r in results):
                add(fk, str(items[unknown_idx[0]][1]), fk)
        elif f.type == "choice":
            tv = str(val)
            choice_toks = set(parser.tokenize(tv))
            picked = False
            for idx in unknown_idx:
                tok = str(items[idx][1])
                if idx + 1 < len(items) and items[idx + 1][0] == "NUM":
                    num_str = str(items[idx + 1][1])
                    if num_str in choice_toks:
                        add(fk, f"{tok} {num_str}", tv)
                        picked = True
                if not picked and len(changed_keys) == 1:
                    add(fk, tok, tv)
        elif f.type == "yes_no":
            yn_words = P.yes | P.no
            for i, (k, v) in enumerate(items):
                if k == "TOK" and v in yn_words:
                    for adj in (i - 1, i + 1):
                        if adj in unknown_idx:
                            add(fk, str(items[adj][1]), fk)
            if len(changed_keys) == 1 and len(unknown_idx) == 1 and not any(r[0] == fk for r in results):
                add(fk, str(items[unknown_idx[0]][1]), fk)
    return results


def _already_active_alias(factory_id: str, register_id: str, field_key: str, phrase: str, target_value: str) -> bool:
    aliases = get_factory_aliases(factory_id, register_id)
    ph = _norm_phrase(phrase)
    if target_value and target_value != field_key:
        existing = aliases["choice_aliases"].get(field_key, {}).get(target_value, [])
        if any(_norm_phrase(x) == ph for x in existing):
            return True
    else:
        existing = aliases["field_aliases"].get(field_key, [])
        if any(_norm_phrase(x) == ph for x in existing):
            return True
    tpl = register_store.get_register(factory_id, register_id)
    if tpl is not None and (f := tpl.field(field_key)) is not None:
        if f.type == "choice":
            for c in f.choices:
                if c.value == target_value and any(_norm_phrase(a) == ph for a in c.spoken_aliases):
                    return True
        elif any(_norm_phrase(a) == ph for a in f.spoken_aliases):
            return True
    return False


def record_phrase_correction(
    factory_id: str,
    register_id: str,
    field_key: str,
    phrase: str,
    target_value: str | None = None,
) -> dict[str, Any] | None:
    """Increment occurrence count for a corrected phrase; suggest once occurrences >= 2."""
    ph = _norm_phrase(phrase)
    if not ph or ph.isdigit():
        return None
    tv = (target_value or field_key).strip()[:60]
    if _already_active_alias(factory_id, register_id, field_key, ph, tv):
        return None

    now_iso = db.iso(db.now())

    def work(tx):
        found = tx.execute(
            "SELECT * FROM learned_phrases "
            "WHERE factory_id = ? AND register_id = ? AND field_key = ? AND phrase = ? AND target_value = ?",
            (factory_id, register_id, field_key, ph, tv),
        )
        if found:
            row = found[0]
            occ = int(row["occurrences"]) + 1
            status = row["status"]
            if status == "candidate" and occ >= SUGGEST_THRESHOLD:
                status = "suggested"
            updated = tx.execute(
                "UPDATE learned_phrases SET occurrences = ?, status = ?, updated_at = ? "
                "WHERE id = ? RETURNING *",
                (occ, status, now_iso, row["id"]),
            )[0]
            return _row_to_dict(updated)
        inserted = tx.execute(
            "INSERT INTO learned_phrases "
            "(factory_id, register_id, field_key, phrase, target_value, occurrences, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 1, 'candidate', ?, ?) RETURNING *",
            (factory_id, register_id, field_key, ph, tv, now_iso, now_iso),
        )[0]
        return _row_to_dict(inserted)

    return db.transaction(work)


def record_phrases_from_correction(
    factory_id: str,
    template: RegisterTemplate | None,
    station: dict | None,
    transcript: str,
    changed_fields: list[dict],
    final_values: dict,
    lang: str = "hi",
) -> list[dict[str, Any]]:
    if template is None or not transcript or not changed_fields:
        return []
    candidates = extract_candidates(template, station, transcript, changed_fields, final_values, lang=lang)
    recorded = []
    for fk, ph, tv in candidates:
        item = record_phrase_correction(factory_id, template.id, fk, ph, tv)
        if item is not None:
            recorded.append(item)
    return recorded


def list_phrases(
    factory_id: str,
    *,
    status: str | None = None,
    register_id: str | None = None,
) -> list[dict[str, Any]]:
    where = ["factory_id = ?"]
    params: list[Any] = [factory_id]
    if status:
        where.append("status = ?")
        params.append(status)
    if register_id:
        where.append("register_id = ?")
        params.append(register_id)
    rows = db.query(
        f"SELECT * FROM learned_phrases WHERE {' AND '.join(where)} ORDER BY occurrences DESC, id DESC",
        tuple(params),
    )
    return [_row_to_dict(r) for r in rows]


def _get_phrase(factory_id: str, phrase_id: int) -> dict:
    rows = db.query(
        "SELECT * FROM learned_phrases WHERE factory_id = ? AND id = ?",
        (factory_id, phrase_id),
    )
    if not rows:
        raise PhraseError(404, "Learned phrase not found")
    return rows[0]


def _check_alias_conflict(
    factory_id: str,
    tpl: RegisterTemplate,
    field_key: str,
    is_choice: bool,
    target_value: str,
    phrase: str,
) -> None:
    """Refuse with 409 if `phrase` is already an active alias for a different field, choice or machine."""
    ph = _norm_phrase(phrase)
    desired = (field_key, target_value if is_choice else "")

    aliases = get_factory_aliases(factory_id, tpl.id)
    for fk, words in aliases["field_aliases"].items():
        if any(_norm_phrase(w) == ph for w in words) and (fk, "") != desired:
            raise PhraseError(409, f"'{phrase}' is already an active alias for field {fk}")
    for fk, by_choice in aliases["choice_aliases"].items():
        for cv, words in by_choice.items():
            if any(_norm_phrase(w) == ph for w in words) and (fk, cv) != desired:
                raise PhraseError(409, f"'{phrase}' is already an active alias for {fk} ({cv})")

    stations = None
    for f in tpl.fields:
        if any(_norm_phrase(a) == ph for a in (*f.spoken_aliases, *f.spoken_units)) and (f.key, "") != desired:
            raise PhraseError(409, f"'{phrase}' is already an active alias for field {f.key}")
        if f.type == "choice":
            for c in f.choices:
                words = (c.value, c.label_en, c.label_hi, *c.spoken_aliases)
                if any(_norm_phrase(a) == ph for a in words) and (f.key, c.value) != desired:
                    raise PhraseError(409, f"'{phrase}' is already an active alias for {f.key} ({c.value})")
            if f.choices_from == "station_machines":
                if stations is None:
                    stations = [s for s in register_store.list_stations(factory_id) if tpl.id in s["register_ids"]]
                for st in stations:
                    for m in st.get("machines") or []:
                        m_name = m.get("name", "")
                        words = (m_name, m.get("name_hi", ""))
                        if m_name and any(_norm_phrase(a) == ph for a in words) and (f.key, m_name) != desired:
                            raise PhraseError(
                                409, f"'{phrase}' is already an active machine name on {f.key} ({m_name})"
                            )


def approve_phrase(factory_id: str, phrase_id: int, *, approved_by: str) -> dict[str, Any]:
    """Approve a suggested phrase and persist the alias (factory_aliases for built-in, new version for custom)."""
    reviewer = (approved_by or "").strip()[:80]
    if not reviewer:
        raise PhraseError(422, "approved_by is required")
    row = _get_phrase(factory_id, phrase_id)
    if row["status"] == "rejected":
        raise PhraseError(409, "Rejected phrase cannot be approved")
    if row["status"] == "approved":
        raise PhraseError(409, "Phrase is already approved")
    if row["status"] != "suggested":
        raise PhraseError(409, "Only suggested phrases can be approved")

    register_id = row["register_id"]
    field_key = row["field_key"]
    phrase = row["phrase"]
    target_value = row["target_value"]
    now_iso = db.iso(db.now())
    applied_version: int | None = None

    if register_id in builtin.BUILTIN:
        tpl = builtin.BUILTIN[register_id]
        field = tpl.field(field_key)
        if field is None:
            raise PhraseError(422, f"Unknown field {field_key} on {register_id}")
        _check_alias_conflict(factory_id, tpl, field_key, field.type == "choice", target_value, phrase)
        choice_val = target_value if field.type == "choice" else ""
        applied_version = tpl.version
        db.transaction(
            lambda tx: tx.execute(
                "INSERT INTO factory_aliases "
                "(factory_id, register_id, field_key, choice_value, phrase, approved_by, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                (factory_id, register_id, field_key, choice_val, phrase, reviewer, now_iso),
            )
        )
    else:
        tpl = register_store.get_register(factory_id, register_id)
        if tpl is None:
            raise PhraseError(404, f"Unknown register {register_id}")
        data = copy.deepcopy(tpl.model_dump(mode="json"))
        field_dict = next((f for f in data["fields"] if f["key"] == field_key), None)
        if field_dict is None:
            raise PhraseError(422, f"Unknown field {field_key} on {register_id}")

        if field_dict["type"] == "choice" and field_dict.get("choices_from") == "station_machines":
            _check_alias_conflict(factory_id, tpl, field_key, True, target_value, phrase)
            # station_machines choices cannot hold choices[] in template schema; keep in factory_aliases
            db.transaction(
                lambda tx: tx.execute(
                    "INSERT INTO factory_aliases "
                    "(factory_id, register_id, field_key, choice_value, phrase, approved_by, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                    (factory_id, register_id, field_key, target_value, phrase, reviewer, now_iso),
                )
            )
            applied_version = tpl.version
        elif field_dict["type"] == "choice":
            choice_dict = next((c for c in field_dict.get("choices", []) if c["value"] == target_value), None)
            if choice_dict is None:
                raise PhraseError(422, f"Unknown choice {target_value} on {field_key}")
            _check_alias_conflict(factory_id, tpl, field_key, True, target_value, phrase)
            aliases = list(choice_dict.get("spoken_aliases") or [])
            if phrase not in aliases:
                if len(aliases) >= MAX_ALIASES:
                    raise PhraseError(422, f"Maximum spoken aliases ({MAX_ALIASES}) reached on {target_value}")
                aliases.append(phrase)
                choice_dict["spoken_aliases"] = aliases
            try:
                saved = register_store.save_register(
                    factory_id, RegisterTemplate.model_validate(data), expected_version=tpl.version
                )
            except register_store.RegisterConflict as exc:
                raise PhraseError(409, "the register changed, try again") from exc
            applied_version = saved.version
        else:
            _check_alias_conflict(factory_id, tpl, field_key, False, target_value, phrase)
            aliases = list(field_dict.get("spoken_aliases") or [])
            if phrase not in aliases:
                if len(aliases) >= MAX_ALIASES:
                    raise PhraseError(422, f"Maximum spoken aliases ({MAX_ALIASES}) reached on {field_key}")
                aliases.append(phrase)
                field_dict["spoken_aliases"] = aliases
            try:
                saved = register_store.save_register(
                    factory_id, RegisterTemplate.model_validate(data), expected_version=tpl.version
                )
            except register_store.RegisterConflict as exc:
                raise PhraseError(409, "the register changed, try again") from exc
            applied_version = saved.version

    updated = db.transaction(
        lambda tx: tx.execute(
            "UPDATE learned_phrases SET status = 'approved', reviewed_by = ?, reviewed_at = ?, "
            "applied_version = ?, updated_at = ? WHERE id = ? AND factory_id = ? AND status = 'suggested' RETURNING *",
            (reviewer, now_iso, applied_version, now_iso, phrase_id, factory_id),
        )
    )
    if not updated:
        raise PhraseError(409, "Only suggested phrases can be approved")
    return _row_to_dict(updated[0])


def reject_phrase(factory_id: str, phrase_id: int, *, rejected_by: str) -> dict[str, Any]:
    reviewer = (rejected_by or "").strip()[:80]
    if not reviewer:
        raise PhraseError(422, "rejected_by is required")
    row = _get_phrase(factory_id, phrase_id)
    if row["status"] == "approved":
        raise PhraseError(409, "Approved phrase cannot be rejected")
    now_iso = db.iso(db.now())
    updated = db.transaction(
        lambda tx: tx.execute(
            "UPDATE learned_phrases SET status = 'rejected', reviewed_by = ?, reviewed_at = ?, updated_at = ? "
            "WHERE id = ? AND factory_id = ? RETURNING *",
            (reviewer, now_iso, now_iso, phrase_id, factory_id),
        )[0]
    )
    return _row_to_dict(updated)
