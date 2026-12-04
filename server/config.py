"""Runtime settings and the three read-only JSON files (station, samples, prompts)."""
import json
import os
from functools import lru_cache
from pathlib import Path

import google.auth
from google.auth.exceptions import GoogleAuthError

SERVER_DIR = Path(__file__).resolve().parent
WEB_DIR = SERVER_DIR.parent / "web"
DOMAIN_DIR = SERVER_DIR / "domain"


def live_video_enabled() -> bool:
    """Dial view is explicitly opt-in; readiness is checked separately at startup."""
    return os.environ.get("GAWAH_LIVE_VIDEO") == "1"


def data_dir() -> Path:
    """Database and stored audio live here. Read on every call so tests can point it elsewhere."""
    path = Path(os.environ.get("DATA_DIR", "./.data"))
    (path / "audio").mkdir(parents=True, exist_ok=True)
    return path


@lru_cache(maxsize=1)
def live_configured() -> bool:
    """Startup readiness, cached for this process. Never expose credential details."""
    override = os.environ.get("GAWAH_GEMINI_LOCATION", "").strip()
    if override:
        os.environ["GOOGLE_CLOUD_LOCATION"] = override
    if (os.environ.get("GOOGLE_GENAI_USE_VERTEXAI", "").strip().upper() != "TRUE"
            or not os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
            or not os.environ.get("GOOGLE_CLOUD_LOCATION", "").strip()):
        return False
    try:
        google.auth.default()
    except (GoogleAuthError, OSError, ValueError):
        return False
    return True


def _load(name: str):
    with open(DOMAIN_DIR / name, encoding="utf-8") as f:
        return json.load(f)


# The first station is the default everywhere (the operator screen without ?station=, the shift
# card, the export, the seed rows). Every station's id is a valid `station_id` for parse and rows.
STATIONS = {s["id"]: s for s in _load("stations.json")}
STATION = next(iter(STATIONS.values()))
SAMPLES = _load("samples.json")
# Templates: ask_machine uses {machines} / {machines_hi} (machine names joined with " ya " / " या ");
# confirm_machine uses {machine} / {machine_hi}; readback uses the four fields plus {machine_hi}.
PROMPTS = _load("prompts.json")


def _load_lang(path: Path):
    """One language pack (server/domain/lang/<code>.json). Its generated number table, when it names one,
    is read here too, so nothing is opened after start-up."""
    pack = _load(f"lang/{path.name}")
    if pack["numbers"]["table"]:
        pack["numbers"]["table"] = _load(f"lang/{pack['numbers']['table']}")
    return pack


DEFAULT_LANG = "hi"
# Order of the buttons on the operator screen: the default first. A pack not listed here comes after, by code.
LANG_ORDER = [DEFAULT_LANG, "mr", "gu", "ta"]
LANGS = {pack["code"]: pack for pack in sorted(
    (_load_lang(p) for p in (DOMAIN_DIR / "lang").glob("*.json") if not p.name.startswith("numbers_")),
    key=lambda pack: (LANG_ORDER.index(pack["code"]) if pack["code"] in LANG_ORDER else len(LANG_ORDER), pack["code"]))}


def get_station(station_id: str):
    """The station dict, or None when the id is unknown."""
    return STATIONS.get(station_id)


def get_lang(code: str):
    """The language pack, or None when the code is unknown."""
    return LANGS.get(code)
