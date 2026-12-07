"""Load and validate the six starter templates and copy them into a factory's registers."""
import copy
import json
from functools import lru_cache
from pathlib import Path

from ..registers import builtin, store
from ..registers.template import RegisterTemplate

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
TEMPLATE_ORDER = (
    "production",
    "safety_inspection",
    "maintenance",
    "inventory",
    "quality_control",
    "shift_handover",
)


@lru_cache(maxsize=1)
def _load_all() -> dict[str, RegisterTemplate]:
    loaded: dict[str, RegisterTemplate] = {}
    for slug in TEMPLATE_ORDER:
        path = TEMPLATES_DIR / f"{slug}.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        tpl = RegisterTemplate.model_validate(raw)
        loaded[tpl.id] = tpl
    return loaded


def list_templates() -> list[RegisterTemplate]:
    return list(_load_all().values())


def get_template(template_id: str) -> RegisterTemplate | None:
    return _load_all().get(template_id)


def _fresh_register_id(factory_id: str, template_id: str) -> str:
    """Pick an unused, non-builtin register slug for this factory."""
    base = f"{template_id}_log" if template_id in builtin.BUILTIN else template_id
    if store.get_register(factory_id, base) is None:
        return base
    for idx in range(2, 1000):
        suffix = f"_{idx}"
        candidate = f"{base[: 40 - len(suffix)]}{suffix}"
        if candidate not in builtin.BUILTIN and store.get_register(factory_id, candidate) is None:
            return candidate
    raise store.RegisterError("too many copies of this template")


def create_from_template(
    factory_id: str,
    template_id: str,
    *,
    register_id: str | None = None,
    name_en: str | None = None,
    name_hi: str | None = None,
) -> RegisterTemplate:
    """Copy a starter template into the factory's own registers as version 1."""
    tpl = get_template(template_id)
    if tpl is None:
        raise KeyError(template_id)
    data = copy.deepcopy(tpl.model_dump(mode="json"))
    if register_id is not None:
        target_id = register_id.strip()
        if target_id not in builtin.BUILTIN and store.get_register(factory_id, target_id) is not None:
            raise store.RegisterError(f"register {target_id} already exists")
        data["id"] = target_id
    else:
        data["id"] = _fresh_register_id(factory_id, tpl.id)
    if name_en is not None and name_en.strip():
        data["name_en"] = name_en.strip()
    if name_hi is not None:
        data["name_hi"] = name_hi.strip()
    data["version"] = 1
    model = RegisterTemplate.model_validate(data)
    return store.save_register(factory_id, model)
