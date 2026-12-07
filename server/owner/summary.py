"""Owner dashboard summary and grounded 5-line daily owner summary, scoped per factory."""
import asyncio
from datetime import timedelta
from typing import Any

from .. import config
from ..accuracy import metrics as accuracy_metrics
from ..agents import analyst
from ..registers import builtin, store as register_store
from ..store import db, events, reviews
from ..tenancy import DEFAULT_FACTORY

DOWNTIME_FIELD_KEYS = ("downtime_min", "downtime_minutes", "downtime")


def _safe_photo_url(url: str | None) -> str | None:
    if isinstance(url, str) and url.startswith("/photos/") and "//" not in url[1:]:
        return url
    return None


def _entry_summary_text(entry: dict, tpl: Any = None) -> str:
    vals = entry.get("values") or {}
    # The fields that broke a limit come first, so the reviewer sees why the entry is here.
    flagged = {r.field for r in (getattr(tpl, "rules", None) or []) if r.id in (entry.get("flags") or [])}
    ordered = sorted(vals.items(), key=lambda kv: kv[0] not in flagged)
    parts = []
    for k, v in ordered:
        if isinstance(v, bool):
            parts.append(f"{k}: {'yes' if v else 'no'}")
        elif v is not None:
            parts.append(f"{k}: {v}")
        if len(parts) >= 4:
            break
    return " · ".join(parts) or f"Entry #{entry['id']}"


def _downtime_minutes_from_entry(entry: dict, tpl) -> tuple[int, bool]:
    """Return (minutes, has_downtime_field) from an entry's values."""
    vals = entry.get("values") or {}
    for key in DOWNTIME_FIELD_KEYS:
        if key in vals:
            val = vals[key]
            if isinstance(val, (int, float)) and not isinstance(val, bool) and val >= 0:
                return int(val), True
    if tpl is not None:
        for f in tpl.fields:
            if f.type == "number" and "downtime" in f.key and f.key in vals:
                val = vals[f.key]
                if isinstance(val, (int, float)) and not isinstance(val, bool) and val >= 0:
                    return int(val), True
    return 0, False


def _rejects_target(tpl, station: dict | None) -> float | None:
    if tpl is None:
        return None
    scoped = builtin.for_station(tpl, station)
    for rule in scoped.rules:
        if rule.field == "rejects" and rule.op in ("above", "outside") and rule.max is not None:
            return float(rule.max)
    return None


def build_summary(factory_id: str) -> dict[str, Any]:
    """Assemble factory-scoped KPI cards, machine counts, attention items, review queue, and accuracy headline."""
    today_day = events.today()
    monday = today_day - timedelta(days=today_day.weekday())
    today_start, today_end = events.day_bounds(today_day, today_day)
    week_start, week_end = events.day_bounds(monday, today_day)

    stations = register_store.list_stations(factory_id)
    stations_by_id = {s["id"]: s for s in stations}
    registers_list = register_store.visible_registers(factory_id)

    tpl_cache: dict[tuple[str, int], Any] = {}

    def get_tpl(reg_id: str, version: int):
        key = (reg_id, version)
        if key not in tpl_cache:
            tpl_cache[key] = (
                register_store.get_register(factory_id, reg_id, version)
                or register_store.get_register(factory_id, reg_id)
            )
        return tpl_cache[key]

    rows_total = db.query(
        "SELECT COUNT(*) AS n FROM rows WHERE factory_id = ? AND source != 'seed'",
        (factory_id,),
    )[0]["n"]
    entries_total = db.query(
        "SELECT COUNT(*) AS n FROM entries WHERE factory_id = ?",
        (factory_id,),
    )[0]["n"]
    has_any_records = (rows_total + entries_total) > 0

    rows_week = db.query(
        "SELECT * FROM rows WHERE factory_id = ? AND source != 'seed' AND created_at >= ? AND created_at < ? "
        "ORDER BY id DESC",
        (factory_id, week_start, week_end),
    )
    for r in rows_week:
        r["temp_out_of_limit"] = bool(r["temp_out_of_limit"])
        r["rejects_over_limit"] = bool(r["rejects_over_limit"])
        r["needs_review"] = bool(r["needs_review"])
    rows_week = reviews.attach(rows_week)
    rows_today = [r for r in rows_week if today_start <= r["created_at"] < today_end]

    entries_week_raw = register_store.list_entries(factory_id, first=monday, last=today_day, limit=10000)
    entries_week = reviews.attach_entries(factory_id, entries_week_raw)
    entries_today = [e for e in entries_week if today_start <= e["created_at"] < today_end]

    pending_rows_raw = db.query(
        "SELECT * FROM rows WHERE factory_id = ? AND source != 'seed' AND needs_review = 1 "
        "AND NOT EXISTS (SELECT 1 FROM reviews WHERE reviews.row_id = rows.id) ORDER BY id DESC",
        (factory_id,),
    )
    for r in pending_rows_raw:
        r["temp_out_of_limit"] = bool(r["temp_out_of_limit"])
        r["rejects_over_limit"] = bool(r["rejects_over_limit"])
        r["needs_review"] = bool(r["needs_review"])
    pending_rows = reviews.attach(pending_rows_raw)

    pending_entries_raw = [
        register_store.entry_dict(r)
        for r in db.query(
            "SELECT * FROM entries WHERE factory_id = ? AND status = 'needs_review' ORDER BY id DESC",
            (factory_id,),
        )
    ]
    pending_entries = [e for e in reviews.attach_entries(factory_id, pending_entries_raw) if not e.get("review")]

    # ---- Card 1: Today's records ----
    today_count = len(rows_today) + len(entries_today)
    records_today = today_count if today_count > 0 else None

    # ---- Card 2: Rejection rate against template target ----
    reject_samples: list[dict[str, Any]] = []
    for r in rows_today:
        st = config.get_station(r["station_id"]) if factory_id == DEFAULT_FACTORY else None
        t_max = ((st or {}).get("limits") or {}).get("rejects", {}).get("max", 5)
        reject_samples.append({
            "rejects": int(r["rejects"]),
            "over": bool(r["rejects_over_limit"]),
            "target_max": t_max,
        })
    for e in entries_today:
        tpl = get_tpl(e["register_id"], e["register_version"])
        vals = e.get("values") or {}
        has_rejects_field = (tpl is not None and tpl.field("rejects") is not None) or ("rejects" in vals)
        val = vals.get("rejects")
        if has_rejects_field and isinstance(val, (int, float)) and not isinstance(val, bool):
            t_max = _rejects_target(tpl, stations_by_id.get(e["station_id"]))
            over = (val > t_max) if t_max is not None else ("rejects_over_limit" in (e.get("flags") or []))
            reject_samples.append({"rejects": int(val), "over": over, "target_max": t_max})

    if reject_samples:
        n_rej = len(reject_samples)
        total_rej = sum(x["rejects"] for x in reject_samples)
        over_cnt = sum(1 for x in reject_samples if x["over"])
        targets = [x["target_max"] for x in reject_samples if x["target_max"] is not None]
        target_max = targets[0] if len(set(targets)) == 1 else (max(targets) if targets else None)
        rate = round(over_cnt / n_rej, 4)
        rejection_rate = {
            "rate": rate,
            "pct": round(rate * 100, 1),
            "over_target_count": over_cnt,
            "records": n_rej,
            "total_rejects": total_rej,
            "avg_rejects": round(total_rej / n_rej, 2),
            "target_max": target_max,
        }
    else:
        rejection_rate = None

    # ---- Card 3: Recorded downtime (minutes) ----
    downtime_rows = db.query(
        "SELECT * FROM downtime WHERE factory_id = ? AND created_at >= ? AND created_at < ? ORDER BY id DESC",
        (factory_id, today_start, today_end),
    )
    downtime_table_mins = sum(int(d["minutes"]) for d in downtime_rows)
    downtime_entry_mins = 0
    downtime_entry_count = 0
    for e in entries_today:
        tpl = get_tpl(e["register_id"], e["register_version"])
        mins, present = _downtime_minutes_from_entry(e, tpl)
        if present:
            downtime_entry_mins += mins
            downtime_entry_count += 1

    if downtime_rows or downtime_entry_count > 0:
        downtime_minutes = downtime_table_mins + downtime_entry_mins
    else:
        downtime_minutes = None

    # ---- Card 4: Pending reviews ----
    pending_count = len(pending_rows) + len(pending_entries)
    pending_reviews = pending_count if has_any_records else None

    # ---- By machine (today & this week) ----
    machine_buckets: dict[tuple[str, str], dict[str, Any]] = {}

    def add_machine(station_id: str, station_name: str, machine: str, is_today: bool) -> None:
        key = (station_id, machine)
        bucket = machine_buckets.get(key)
        if bucket is None:
            label = machine if machine == station_name else f"{machine} ({station_name})"
            bucket = {
                "station_id": station_id,
                "station_name": station_name,
                "machine": machine,
                "label": label,
                "today": 0,
                "week": 0,
            }
            machine_buckets[key] = bucket
        bucket["week"] += 1
        if is_today:
            bucket["today"] += 1

    for r in rows_week:
        add_machine(
            r["station_id"],
            r["station_name"] or r["station_id"],
            r["machine"] or r["station_name"] or r["station_id"],
            today_start <= r["created_at"] < today_end,
        )
    for e in entries_week:
        st_name = (stations_by_id.get(e["station_id"]) or {}).get("name") or e["station_id"]
        machine = str((e.get("values") or {}).get("machine") or st_name)
        add_machine(e["station_id"], st_name, machine, today_start <= e["created_at"] < today_end)

    by_machine = sorted(machine_buckets.values(), key=lambda x: (-x["week"], -x["today"], x["label"]))

    # ---- Needs attention (out-of-limit & failed dial checks) ----
    attention_seen: set[tuple[str, int]] = set()
    needs_attention: list[dict[str, Any]] = []

    def push_row_attention(r: dict) -> None:
        if ("row", r["id"]) in attention_seen or r.get("review"):
            return  # a supervisor already approved or rejected it: nothing left to look at
        reasons = []
        if r["temp_out_of_limit"]:
            reasons.append("temp_out_of_limit")
        if r["rejects_over_limit"]:
            reasons.append("rejects_over_limit")
        if r["witness_status"] in ("mismatch", "unreadable"):
            reasons.append(f"dial_{r['witness_status']}")
        if not reasons and r["needs_review"]:
            reasons.append("needs_review")
        if not reasons:
            return
        attention_seen.add(("row", r["id"]))
        day_str = events.to_ist(r["created_at"])[:10]
        needs_attention.append({
            "kind": "row",
            "id": r["id"],
            "station_id": r["station_id"],
            "station_name": r["station_name"] or r["station_id"],
            "machine": r["machine"],
            "register_id": builtin.PRODUCTION_ID,
            "register_name": builtin.PRODUCTION.name_en,
            "register_version": builtin.PRODUCTION.version,
            "register_label": f"{builtin.PRODUCTION.name_en} v{builtin.PRODUCTION.version}",
            "created_at": r["created_at"],
            "reasons": reasons,
            "summary": f"Batch {r['batch_no']} · Temp {r['temperature_c']} °C · Rejects {r['rejects']}",
            "photo_url": _safe_photo_url(r.get("photo_url")),
            "dial_status": r["witness_status"],
            "dial_reading": r["witness_reading"],
            "needs_review": r["needs_review"],
            "reviewed": bool(r.get("review")),
            "entry_url": f"/audit?date={day_str}#row-{r['id']}",
        })

    def push_entry_attention(e: dict) -> None:
        if ("entry", e["id"]) in attention_seen or e.get("review"):
            return  # a supervisor already approved or rejected it: nothing left to look at
        witness_bad = [
            (fk, w)
            for fk, w in (e.get("witness") or {}).items()
            if w.get("status") in ("mismatch", "unreadable")
        ]
        reasons = list(e.get("flags") or [])
        for _, w in witness_bad:
            reasons.append(f"dial_{w['status']}")
        if not reasons and e["status"] == "needs_review":
            reasons.append("needs_review")
        if not reasons:
            return
        attention_seen.add(("entry", e["id"]))
        tpl = get_tpl(e["register_id"], e["register_version"])
        reg_name = tpl.name_en if tpl else e["register_id"]
        st_name = (stations_by_id.get(e["station_id"]) or {}).get("name") or e["station_id"]
        machine = str((e.get("values") or {}).get("machine") or st_name)
        first_w = next(iter((e.get("witness") or {}).values()), {})
        day_str = events.to_ist(e["created_at"])[:10]
        needs_attention.append({
            "kind": "entry",
            "id": e["id"],
            "station_id": e["station_id"],
            "station_name": st_name,
            "machine": machine,
            "register_id": e["register_id"],
            "register_name": reg_name,
            "register_version": e["register_version"],
            "register_label": f"{reg_name} v{e['register_version']}",
            "created_at": e["created_at"],
            "reasons": reasons,
            "summary": _entry_summary_text(e, get_tpl(e["register_id"], e["register_version"])),
            "photo_url": _safe_photo_url(first_w.get("photo_url")),
            "dial_status": first_w.get("status", "none"),
            "dial_reading": first_w.get("reading"),
            "needs_review": e["status"] == "needs_review",
            "reviewed": bool(e.get("review")),
            "entry_url": f"/audit?date={day_str}#entry-{e['id']}",
        })

    for r in rows_today:
        push_row_attention(r)
    for r in pending_rows:
        push_row_attention(r)
    for e in entries_today:
        push_entry_attention(e)
    for e in pending_entries:
        push_entry_attention(e)

    needs_attention.sort(key=lambda x: (x["created_at"], x["id"]), reverse=True)

    # ---- Review queue (pending rows & entries, labelled with register name + version) ----
    review_queue: list[dict[str, Any]] = []
    for r in pending_rows:
        review_queue.append({
            "kind": "row",
            "id": r["id"],
            "station_id": r["station_id"],
            "station_name": r["station_name"] or r["station_id"],
            "machine": r["machine"],
            "register_id": builtin.PRODUCTION_ID,
            "register_name": builtin.PRODUCTION.name_en,
            "register_version": builtin.PRODUCTION.version,
            "register_label": f"{builtin.PRODUCTION.name_en} v{builtin.PRODUCTION.version}",
            "created_at": r["created_at"],
            "summary": f"Batch {r['batch_no']} · {r['machine']} · Spoken {r['temperature_c']} °C",
            "has_dial": True,
            "spoken_value": r["temperature_c"],
            "dial_reading": r["witness_reading"],
            "dial_status": r["witness_status"],
            "photo_url": _safe_photo_url(r.get("photo_url")),
            "flags": [k for k, cond in (("temp_out_of_limit", r["temp_out_of_limit"]), ("rejects_over_limit", r["rejects_over_limit"])) if cond],
        })
    for e in pending_entries:
        tpl = get_tpl(e["register_id"], e["register_version"])
        reg_name = tpl.name_en if tpl else e["register_id"]
        st_name = (stations_by_id.get(e["station_id"]) or {}).get("name") or e["station_id"]
        machine = str((e.get("values") or {}).get("machine") or st_name)
        witness = e.get("witness") or {}
        first_fk = next(iter(witness), None)
        first_w = witness.get(first_fk, {}) if first_fk else {}
        review_queue.append({
            "kind": "entry",
            "id": e["id"],
            "station_id": e["station_id"],
            "station_name": st_name,
            "machine": machine,
            "register_id": e["register_id"],
            "register_name": reg_name,
            "register_version": e["register_version"],
            "register_label": f"{reg_name} v{e['register_version']}",
            "created_at": e["created_at"],
            "summary": _entry_summary_text(e, get_tpl(e["register_id"], e["register_version"])),
            "has_dial": bool(witness),
            "field_key": first_fk,
            "spoken_value": (e.get("values") or {}).get(first_fk) if first_fk else None,
            "dial_reading": first_w.get("reading"),
            "dial_status": first_w.get("status", "none"),
            "photo_url": _safe_photo_url(first_w.get("photo_url")),
            "flags": list(e.get("flags") or []),
        })
    review_queue.sort(key=lambda x: (x["created_at"], x["id"]), reverse=True)

    # ---- Accuracy headline ----
    acc = accuracy_metrics.compute_metrics(factory_id)
    accuracy_summary = {
        "has_data": acc["has_data"],
        "first_try_accuracy": acc["first_try_accuracy"],
        "total_attempts": acc["total_attempts"],
        "first_try_count": acc["first_try_count"],
        "empty_label": acc["empty_label"],
    }

    return {
        "factory_id": factory_id,
        "date": today_day.isoformat(),
        "has_data": has_any_records,
        "empty_label": "no data yet",
        "records_today": records_today,
        "rejection_rate": rejection_rate,
        "downtime_minutes": downtime_minutes,
        "pending_reviews": pending_reviews,
        "by_machine": by_machine,
        "needs_attention": needs_attention,
        "review_queue": review_queue,
        "accuracy": accuracy_summary,
        "stations": [
            {"id": s["id"], "name": s["name"], "name_hi": s.get("name_hi", ""), "register_ids": s["register_ids"]}
            for s in stations
        ],
        "registers": [
            {"id": r.id, "name_en": r.name_en, "name_hi": r.name_hi, "version": r.version}
            for r in registers_list
        ],
    }


def _daily_summary_facts(factory_id: str) -> dict[str, Any]:
    summary = build_summary(factory_id)
    day_str = summary["date"]
    period = f"{day_str} to {day_str} (IST)"
    rec_n = summary["records_today"] or 0
    rej = summary["rejection_rate"]
    down_m = summary["downtime_minutes"]
    pend_n = summary["pending_reviews"] or 0
    att_n = len(summary["needs_attention"])

    figures = [
        {"label": "Records logged today", "value": rec_n, "period": period},
        {"label": "Attention items (out of limit or dial alerts)", "value": att_n, "period": period},
        {"label": "Pending supervisor reviews", "value": pend_n, "period": period},
    ]
    if rej is not None:
        figures.append({"label": "Records over reject limit", "value": rej["over_target_count"], "period": period})
        figures.append({"label": "Total rejects today", "value": rej["total_rejects"], "period": period})
        figures.append({"label": "Rejection rate percent", "value": rej["pct"], "period": period})
    if down_m is not None:
        figures.append({"label": "Recorded downtime minutes", "value": down_m, "period": period})
    for m in summary["by_machine"][:4]:
        figures.append({"label": f"{m['label']} records today", "value": m["today"], "period": period})
    acc = summary["accuracy"]
    if acc["has_data"] and acc["first_try_accuracy"] is not None:
        figures.append({
            "label": "First-try voice accuracy percent",
            "value": round(acc["first_try_accuracy"] * 100, 1),
            "period": period,
        })
    return {
        "period": period,
        "summary": summary,
        "figures": figures,
    }


def daily_summary_template(facts: dict[str, Any], lang: str = "en") -> list[str]:
    """Five grounded lines built strictly from the factory's combined figures."""
    s = facts["summary"]
    period = facts["period"]
    rec_n = s["records_today"] or 0
    rej = s["rejection_rate"]
    down_m = s["downtime_minutes"]
    pend_n = s["pending_reviews"] or 0
    att_n = len(s["needs_attention"])

    if lang == "hi":
        line1 = f"आज {period} में कुल {rec_n} रिकॉर्ड दर्ज हुए।"
        if rej is not None:
            line2 = f"रिजेक्ट दर {rej['pct']}% रही ({rej['over_target_count']} रिकॉर्ड सीमा से ऊपर, {att_n} ध्यान देने योग्य)।"
        elif att_n > 0:
            line2 = f"ध्यान देने योग्य अलर्ट: {att_n} रिकॉर्ड।"
        else:
            line2 = "आज कोई रिजेक्ट या सीमा-बाहर अलर्ट दर्ज नहीं हुआ।"
        line3 = (f"आज दर्ज डाउनटाइम: {down_m} मिनट।" if down_m is not None
                 else "आज कोई डाउनटाइम दर्ज नहीं हुआ।")
        line4 = (f"सुपरवाइज़र जाँच बाकी: {pend_n} रिकॉर्ड।" if pend_n > 0
                 else "कोई रिकॉर्ड जाँच के लिए लंबित नहीं है।")
        line5 = ("सुझाव: पहले जाँच बाकी और अलर्ट वाले रिकॉर्ड की जाँच करें।" if (pend_n or att_n)
                 else "सुझाव: अगली शिफ्ट में मशीन रीडिंग और डायल फोटो नियमित जाँचें।")
        return [line1, line2, line3, line4, line5]

    line1 = f"Records logged today: {rec_n} in {period}."
    if rej is not None:
        line2 = f"Rejection rate: {rej['pct']}% ({rej['over_target_count']} over target, {att_n} needing attention)."
    elif att_n > 0:
        line2 = f"Attention items today: {att_n} flagged readings or dial checks."
    else:
        line2 = "No reject alerts or out-of-limit readings logged today."
    line3 = (f"Recorded downtime today: {down_m} minutes." if down_m is not None
             else "No downtime was recorded today.")
    line4 = (f"Pending supervisor reviews: {pend_n}." if pend_n > 0
             else "No records are waiting for supervisor review.")
    line5 = ("Suggested focus: inspect the flagged items and clear pending reviews first." if (pend_n or att_n)
             else "Suggested focus: check machine readings and dial photos during the next shift.")
    return [line1, line2, line3, line4, line5]


def _daily_summary_message(evidence: analyst._Evidence, facts: dict[str, Any], lang: str) -> str:
    figures = evidence.register(facts["figures"])
    lines = "\n".join(f'{f["id"]} {f["label"]} = {f["value"]}' for f in figures)
    return (
        f"Write the daily owner summary in {analyst.LANGUAGES[lang]}.\n\n"
        f"Period (write it exactly, once, in line 1) = {facts['period']}\n"
        f"Figures (each line is figure_id label = value; all are valid in figure_ids):\n{lines}"
    )


async def generate_daily_summary(factory_id: str, lang: str = "en") -> dict[str, Any]:
    """Write a 5-line factory summary grounded strictly in real figures, enforcing the analyst honesty check."""
    lang = lang if lang in analyst.LANGUAGES else "en"
    facts = await asyncio.to_thread(_daily_summary_facts, factory_id)
    template = {
        "lines": daily_summary_template(facts, lang),
        "figures": facts["figures"],
        "source": "template",
        "lang": lang,
        "period": facts["period"],
    }
    if not analyst._ready():
        return template

    evidence = analyst._Evidence(None)

    async def run():
        return await analyst._converse(
            evidence,
            lambda: _daily_summary_message(evidence, facts, lang),
            analyst._handover_check(evidence),
            "analyst_daily_summary.md",
            functions=[],
        )

    try:
        result = await analyst._guarded(run, analyst.HANDOVER_TIMEOUT_SECONDS, analyst.HANDOVER_LOCK_WAIT_SECONDS)
    except Exception:  # not configured, busy, slow, or a number that is not in the data: use the plain template
        return template
    return {
        "lines": result["lines"],
        "figures": result["figures"],
        "source": "model",
        "lang": lang,
        "period": facts["period"],
    }
