"""Replay CLI & gate: re-evaluate a factory's logged voice test set against proposed alias/prompt changes.

Usage:
    python -m server.accuracy.replay --factory <factory_id> [--include-suggested] [--proposal path.json] [--audio]
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .. import config
from ..domain import parser
from ..registers import builtin, store as register_store, voice as register_voice
from ..store import db
from . import consent, log as accuracy_log, phrases


def _build_overlay(proposed_aliases: list[dict] | None) -> dict[str, dict[str, Any]]:
    """Group proposed alias dicts by register_id -> {field_aliases, choice_aliases}."""
    by_reg: dict[str, dict[str, Any]] = {}
    for item in proposed_aliases or []:
        reg_id = item["register_id"]
        fk = item["field_key"]
        ph = item["phrase"]
        tv = item.get("target_value") or item.get("choice_value") or ""
        bucket = by_reg.setdefault(reg_id, {"field_aliases": {}, "choice_aliases": {}})
        if tv and tv != fk:
            bucket["choice_aliases"].setdefault(fk, {}).setdefault(tv, []).append(ph)
        else:
            bucket["field_aliases"].setdefault(fk, []).append(ph)
    return by_reg


def _predict_values(
    factory_id: str,
    item: dict[str, Any],
    *,
    transcript: str,
    overlay_by_reg: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    reg_id = item["register_id"]
    station_id = item["station_id"]
    overlay = (overlay_by_reg or {}).get(reg_id)

    station = register_store.get_station(factory_id, station_id)
    if station is not None and not station.get("legacy"):
        tpl = register_store.template_for_station(
            factory_id, station, reg_id, item.get("template_version")
        ) or register_store.get_register(factory_id, reg_id)
        if tpl is not None:
            parsed = register_voice.parse(
                tpl, station, transcript, factory_id=factory_id, extra_aliases=overlay
            )
            return accuracy_log.clean_values(parsed["values"])

    if reg_id == builtin.PRODUCTION_ID:
        legacy = config.get_station(station_id) if factory_id == "default" else None
        if legacy is not None:
            parsed = parser.parse(
                transcript, legacy, factory_id=factory_id, extra_aliases=overlay
            )
            return accuracy_log.clean_values(parsed["fields"])
        tpl = builtin.for_station(builtin.PRODUCTION, station)
        parsed = register_voice.parse(
            tpl, station, transcript, factory_id=factory_id, extra_aliases=overlay
        )
        return accuracy_log.clean_values(parsed["values"])

    tpl = register_store.get_register(factory_id, reg_id, item.get("template_version"))
    if tpl is not None:
        parsed = register_voice.parse(
            tpl, station, transcript, factory_id=factory_id, extra_aliases=overlay
        )
        return accuracy_log.clean_values(parsed["values"])
    return {}


def default_transcribe(audio_bytes: bytes, mime_type: str) -> str:
    """Opt-in audio transcription via Gemini Flash (Vertex ADC only)."""
    from google import genai
    from google.genai import types
    import os

    if not config.live_configured():
        raise RuntimeError("Vertex AI is not configured for audio replay")
    client = genai.Client()
    response = client.models.generate_content(
        model=os.environ.get("GAWAH_TRANSCRIBE_MODEL", "gemini-3.8-flash"),
        contents=[
            "Transcribe the factory worker's spoken utterance verbatim. Return only the words heard.",
            types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
        ],
    )
    return (response.text or "").strip()


def run_replay(
    factory_id: str,
    *,
    proposed_aliases: list[dict] | None = None,
    include_audio: bool = False,
    transcribe_fn=None,
) -> dict[str, Any]:
    """Replay a factory's logged test set and check for first-try accuracy regressions."""
    logs = accuracy_log.list_logs(factory_id, limit=500)
    test_cases = [
        item for item in logs
        if not item["discarded"] and item["transcript"] and item["final_values"]
    ]
    if not test_cases:
        return {
            "factory_id": factory_id,
            "total": 0,
            "before_correct": 0,
            "after_correct": 0,
            "before_accuracy": None,
            "after_accuracy": None,
            "delta": None,
            "regressed": False,
            "regressions": [],
            "improvements": [],
            "audio_replayed": 0,
            "audio_skipped_reason": None,
        }

    audio_by_log: dict[int, dict[str, Any]] = {}
    audio_skipped_reason: str | None = None
    if include_audio:
        if not consent.is_enabled(factory_id):
            audio_skipped_reason = "consent_disabled"
        else:
            for clip in consent.list_audio(factory_id, limit=500):
                if clip.get("log_id"):
                    audio_by_log[int(clip["log_id"])] = clip

    overlay_by_reg = _build_overlay(proposed_aliases)
    has_proposal = bool(proposed_aliases)

    before_correct = 0
    after_correct = 0
    regressions = []
    improvements = []
    audio_replayed = 0
    data_base = config.data_dir().resolve()

    for item in test_cases:
        ground_truth = accuracy_log.clean_values(item["final_values"])
        transcript = item["transcript"]
        if include_audio and item["id"] in audio_by_log and consent.is_enabled(factory_id):
            clip = audio_by_log[item["id"]]
            clip_path = (data_base / clip["file_path"]).resolve()
            if data_base in clip_path.parents and clip_path.is_file():
                fn = transcribe_fn or default_transcribe
                transcript = fn(clip_path.read_bytes(), clip["mime_type"])
                audio_replayed += 1

        if has_proposal:
            before_pred = _predict_values(factory_id, item, transcript=item["transcript"], overlay_by_reg=None)
            before_ok = (before_pred == ground_truth)
        else:
            before_ok = bool(item["first_try"])

        after_pred = _predict_values(factory_id, item, transcript=transcript, overlay_by_reg=overlay_by_reg)
        after_ok = (after_pred == ground_truth)

        if before_ok:
            before_correct += 1
        if after_ok:
            after_correct += 1
        if before_ok and not after_ok:
            regressions.append({
                "log_id": item["id"],
                "register_id": item["register_id"],
                "transcript": transcript,
                "expected": ground_truth,
                "got": after_pred,
            })
        elif not before_ok and after_ok:
            improvements.append({
                "log_id": item["id"],
                "register_id": item["register_id"],
                "transcript": transcript,
            })

    total = len(test_cases)
    before_acc = round(before_correct / total, 4)
    after_acc = round(after_correct / total, 4)
    delta = round(after_acc - before_acc, 4)
    regressed = after_acc < before_acc

    return {
        "factory_id": factory_id,
        "total": total,
        "before_correct": before_correct,
        "after_correct": after_correct,
        "before_accuracy": before_acc,
        "after_accuracy": after_acc,
        "delta": delta,
        "regressed": regressed,
        "regressions": regressions,
        "improvements": improvements,
        "audio_replayed": audio_replayed,
        "audio_skipped_reason": audio_skipped_reason,
    }


def _parse_inline_alias(spec: str) -> dict[str, str]:
    parts = spec.split(":", 3)
    if len(parts) < 3:
        raise ValueError(f"Invalid --alias {spec!r}; expected register_id:field_key:phrase[:choice_value]")
    return {
        "register_id": parts[0],
        "field_key": parts[1],
        "phrase": parts[2],
        "target_value": parts[3] if len(parts) == 4 else parts[1],
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Replay a factory's logged voice test set.")
    ap.add_argument("--factory", required=True, help="Factory ID to replay")
    ap.add_argument("--include-suggested", action="store_true",
                    help="Overlay currently suggested learned phrases as the proposed change")
    ap.add_argument("--proposal", help="Path to JSON list of proposed aliases")
    ap.add_argument("--alias", action="append", default=[],
                    help="Inline alias register_id:field_key:phrase[:choice_value]")
    ap.add_argument("--audio", action="store_true",
                    help="Opt-in: replay consented audio clips via Gemini transcription")
    args = ap.parse_args(argv)

    proposed: list[dict] = []
    if args.include_suggested:
        proposed.extend(phrases.list_phrases(args.factory, status="suggested"))
    if args.proposal:
        proposed.extend(json.loads(Path(args.proposal).read_text(encoding="utf-8")))
    for spec in args.alias:
        proposed.append(_parse_inline_alias(spec))

    result = run_replay(args.factory, proposed_aliases=proposed or None, include_audio=args.audio)
    if result["total"] == 0:
        print(f"[{args.factory}] no data yet (0 logged voice entries with transcript)")
        return 0

    print(
        f"[{args.factory}] replayed {result['total']} entries: "
        f"before={result['before_correct']}/{result['total']} ({result['before_accuracy']:.1%}), "
        f"after={result['after_correct']}/{result['total']} ({result['after_accuracy']:.1%}), "
        f"delta={result['delta']:+.1%}"
    )
    if args.audio:
        if result["audio_skipped_reason"] == "consent_disabled":
            print("Audio replay skipped: audio consent is off for this factory.")
        else:
            print(f"Audio clips replayed: {result['audio_replayed']}")
    if result["regressed"]:
        print(f"REGRESSION DETECTED ({len(result['regressions'])} regressed entries): refusing change.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
