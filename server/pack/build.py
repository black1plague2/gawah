"""Turn one register entry of a pack into a RegisterTemplate that the register engine accepts.

Nothing here touches the database. Problems come back as Issues with the JSON path of the bad value.
"""
import copy
from dataclasses import dataclass

from pydantic import ValidationError

from ..registers import builtin
from ..registers.template import FieldDef, RegisterTemplate, Rule
from ..studio import templates as studio_templates
from .schema import PackRegister


@dataclass(frozen=True)
class Issue:
    path: str
    en: str
    hi: str

    def as_dict(self) -> dict:
        return {"path": self.path, "message": f"{self.en} / {self.hi}", "message_en": self.en, "message_hi": self.hi}


def json_path(loc, prefix: str = "") -> str:
    out = prefix
    for part in loc:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}" if out else str(part)
    return out


def pydantic_issues(exc: ValidationError, prefix: str = "") -> list[Issue]:
    """Plain-English issues from a pydantic error, each with its JSON path (under `prefix`, if given)."""
    issues = []
    for err in exc.errors():
        path = json_path(err.get("loc", ()), prefix)
        kind = err.get("type", "")
        msg = str(err.get("msg", "invalid")).removeprefix("Value error, ")
        if kind == "extra_forbidden":
            issues.append(Issue(path, "This key is not allowed here. Check the spelling.",
                                "यह नाम यहाँ नहीं चलता। वर्तनी जाँचें।"))
        elif kind == "missing":
            issues.append(Issue(path, "This is required but missing.", "यह ज़रूरी है पर दिया नहीं गया।"))
        elif kind == "too_long":
            issues.append(Issue(path, f"Too many items or too long ({msg[:120]}).", "बहुत ज़्यादा प्रविष्टियाँ हैं या बहुत लंबा है।"))
        else:
            issues.append(Issue(path, msg[:200], "यह मान सही नहीं है। अंग्रेज़ी संदेश देखें।"))
    return issues


_with_path = pydantic_issues


FIELD_SIMPLE = ("label_en", "label_hi", "unit", "unit_hi", "min", "max", "required", "integer", "tolerance", "dial_hint")
RULE_SIMPLE = ("min", "max", "value", "action", "message_en", "message_hi")


def build_register(reg: PackRegister, at: str) -> tuple[RegisterTemplate | None, list[Issue]]:
    """`at` is the JSON path of this register in the pack, e.g. "registers[0]"."""
    issues: list[Issue] = []
    if reg.id in builtin.BUILTIN:
        return None, [Issue(f"{at}.id", f"'{reg.id}' is a built-in register id. Pick another id, such as '{reg.id}_log'.",
                            f"'{reg.id}' पहले से बना रजिस्टर है। कोई दूसरा id चुनें, जैसे '{reg.id}_log'।")]
    if bool(reg.from_template) == bool(reg.template):
        return None, [Issue(at, "Give either from_template or template, not both and not neither.",
                            "from_template या template में से ठीक एक दें।")]

    if reg.template is not None:
        if any((reg.field_overrides, reg.remove_fields, reg.add_fields, reg.rule_overrides, reg.remove_rules, reg.add_rules)):
            issues.append(Issue(at, "A full template cannot also have overrides. Put the changes in the template itself.",
                                "पूरे template के साथ बदलाव नहीं चलते। बदलाव template में ही लिखें।"))
        data = copy.deepcopy(reg.template)
        data["id"] = reg.id
        data.pop("version", None)
        if reg.name_en:
            data["name_en"] = reg.name_en
        if reg.name_hi is not None:
            data["name_hi"] = reg.name_hi
        try:
            return (RegisterTemplate.model_validate(data) if not issues else None), issues
        except ValidationError as exc:
            return None, issues + _with_path(exc, f"{at}.template")

    base = studio_templates.get_template(reg.from_template)
    if base is None:
        return None, [Issue(f"{at}.from_template", f"There is no starter template called '{reg.from_template}'.",
                            f"'{reg.from_template}' नाम का कोई स्टार्टर टेम्पलेट नहीं है।")]
    data = copy.deepcopy(base.model_dump(mode="json"))
    data["id"] = reg.id
    data["version"] = 1
    if reg.name_en:
        data["name_en"] = reg.name_en
    if reg.name_hi is not None:
        data["name_hi"] = reg.name_hi

    fields = {f["key"]: f for f in data["fields"]}
    for key, ov in reg.field_overrides.items():
        target = fields.get(key)
        if target is None:
            issues.append(Issue(f"{at}.field_overrides.{key}", f"The template has no field '{key}'.",
                                f"टेम्पलेट में '{key}' नाम का खाना नहीं है।"))
            continue
        for name in FIELD_SIMPLE:
            value = getattr(ov, name)
            if value is not None:
                target[name] = value
        for name, extra in (("spoken_aliases", ov.add_spoken_aliases), ("spoken_units", ov.add_spoken_units)):
            for word in extra:
                if word not in target[name]:
                    target[name].append(word)

    for i, key in enumerate(reg.remove_fields):
        if key not in fields:
            issues.append(Issue(f"{at}.remove_fields[{i}]", f"The template has no field '{key}' to remove.",
                                f"हटाने के लिए टेम्पलेट में '{key}' खाना नहीं है।"))
    data["fields"] = [f for f in data["fields"] if f["key"] not in set(reg.remove_fields)]

    for i, raw in enumerate(reg.add_fields):
        try:
            data["fields"].append(FieldDef.model_validate(raw).model_dump(mode="json"))
        except ValidationError as exc:
            issues.extend(_with_path(exc, f"{at}.add_fields[{i}]"))

    rules = {r["id"]: r for r in data["rules"]}
    for rid, ov in reg.rule_overrides.items():
        target = rules.get(rid)
        if target is None:
            issues.append(Issue(f"{at}.rule_overrides.{rid}", f"The template has no rule '{rid}'.",
                                f"टेम्पलेट में '{rid}' नाम का नियम नहीं है।"))
            continue
        for name in RULE_SIMPLE:
            value = getattr(ov, name)
            if value is not None:
                target[name] = value

    for i, rid in enumerate(reg.remove_rules):
        if rid not in rules:
            issues.append(Issue(f"{at}.remove_rules[{i}]", f"The template has no rule '{rid}' to remove.",
                                f"हटाने के लिए टेम्पलेट में '{rid}' नियम नहीं है।"))
    data["rules"] = [r for r in data["rules"] if r["id"] not in set(reg.remove_rules)]

    for i, raw in enumerate(reg.add_rules):
        try:
            data["rules"].append(Rule.model_validate(raw).model_dump(mode="json"))
        except ValidationError as exc:
            issues.extend(_with_path(exc, f"{at}.add_rules[{i}]"))

    if issues:
        return None, issues
    try:
        return RegisterTemplate.model_validate(data), []
    except ValidationError as exc:
        return None, _with_path(exc, at)
