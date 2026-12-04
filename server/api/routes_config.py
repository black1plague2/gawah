from fastapi import APIRouter

from .. import config

router = APIRouter()
VERSION = "0.1.0"


@router.get("/api/health")
def health():
    return {"status": "ok", "version": VERSION}


@router.get("/api/config")
def get_config():
    configured = config.live_configured()
    return {
        "station": config.STATION,  # the default station; the operator screen uses it without ?station=
        "stations": list(config.STATIONS.values()),
        "engines": {
            "browser": {"label": "Browser speech (no key)"},
            "live": {"configured": configured, **({"video": True} if configured and config.live_video_enabled() else {})},
        },
        "samples": config.SAMPLES,
        "prompts": config.PROMPTS,
        # One entry per language pack, the default (Hindi) first. `samples` are that language's own
        # tester samples; the top-level `samples` above stay the Hindi ones.
        "languages": [
            {**{k: pack[k] for k in ("code", "locale", "name", "name_en", "status", "labels", "prompts")},
             "samples": [{**s, "lang": pack["code"]} for s in pack["samples"]]}
            for pack in config.LANGS.values()
        ],
    }
