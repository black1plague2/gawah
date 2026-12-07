"""The register template: what one kind of record looks like in one factory.

A template is plain JSON. This module is its only definition and its only validator; the rest of the engine
(engine, voice, entries) trusts a RegisterTemplate that got through here.
"""
import re
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,39}$")]
Label = Annotated[str, StringConstraints(max_length=80)]
Word = Annotated[str, StringConstraints(min_length=1, max_length=40)]
FieldType = Literal["number", "text", "choice", "yes_no", "photo", "qr"]
RuleOp = Literal["outside", "above", "below", "is", "is_not"]
RuleAction = Literal["flag", "needs_review"]

MAX_FIELDS = 40
MAX_RULES = 40
MAX_CHOICES = 60
MAX_ALIASES = 20
NUMERIC_OPS = {"outside", "above", "below"}
# Fields a worker fills by speaking. Photos and QR codes come from the camera, never from the voice.
VOICE_TYPES = {"number", "text", "choice", "yes_no"}


class Choice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: Annotated[str, StringConstraints(min_length=1, max_length=60)]
    label_en: Label = ""
    label_hi: Label = ""
    spoken_aliases: list[Word] = Field(default_factory=list, max_length=MAX_ALIASES)


class FieldDef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: Slug
    label_en: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    label_hi: Label = ""
    spoken_aliases: list[Word] = Field(default_factory=list, max_length=MAX_ALIASES)  # words that name the field
    spoken_units: list[Word] = Field(default_factory=list, max_length=MAX_ALIASES)  # words said after a number
    type: FieldType
    unit: Annotated[str, StringConstraints(max_length=20)] = ""
    unit_hi: Annotated[str, StringConstraints(max_length=20)] = ""
    integer: bool = False  # numbers only: whole numbers
    choices: list[Choice] = Field(default_factory=list, max_length=MAX_CHOICES)
    choices_from: Optional[Literal["station_machines"]] = None  # the choices are the station's own machines
    required: bool = True
    min: Optional[float] = None  # hard limits: a value outside them is a mistake and is refused
    max: Optional[float] = None
    witness: Optional[Literal["dial"]] = None  # a photo of a dial is checked against the number
    tolerance: Optional[float] = Field(default=None, ge=0)  # how far the dial and the number may differ
    dial_hint: Annotated[str, StringConstraints(max_length=600)] = ""

    @field_validator("choices", mode="before")
    @classmethod
    def plain_choices(cls, value):
        """A choice may be written as a bare string."""
        return [{"value": c} if isinstance(c, str) else c for c in value or []]

    @model_validator(mode="after")
    def coherent(self):
        t = self.type
        if t == "choice":
            if not self.choices and not self.choices_from:
                raise ValueError(f"{self.key}: a choice field needs choices")
            if self.choices and self.choices_from:
                raise ValueError(f"{self.key}: give choices or choices_from, not both")
            if len({c.value for c in self.choices}) != len(self.choices):
                raise ValueError(f"{self.key}: choice values must be different")
        elif self.choices or self.choices_from:
            raise ValueError(f"{self.key}: only a choice field has choices")
        if t != "number":
            if self.min is not None or self.max is not None or self.integer or self.witness or self.tolerance is not None:
                raise ValueError(f"{self.key}: min, max, integer and witness are for number fields")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"{self.key}: min is above max")
        if self.witness and not self.integer:
            raise ValueError(f"{self.key}: a dial photo check needs a whole-number field (integer: true)")
        if self.spoken_units and t != "number":
            raise ValueError(f"{self.key}: spoken_units are for number fields")
        return self


class Rule(BaseModel):
    """If the value of `field` breaks the rule, record the rule's id on the entry; `needs_review` also holds it
    for a supervisor."""
    model_config = ConfigDict(extra="forbid")
    id: Slug
    field: Slug
    op: RuleOp
    min: Optional[float] = None  # outside: below min or above max
    max: Optional[float] = None  # outside and above: above max. below: below `min`
    value: Optional[str | bool] = None  # is / is_not: a choice value, text, or yes/no
    action: RuleAction = "flag"
    message_en: Label = ""
    message_hi: Label = ""

    @model_validator(mode="after")
    def coherent(self):
        if self.op == "outside" and self.min is None and self.max is None:
            raise ValueError(f"{self.id}: outside needs min or max")
        if self.op == "above" and self.max is None:
            raise ValueError(f"{self.id}: above needs max")
        if self.op == "below" and self.min is None:
            raise ValueError(f"{self.id}: below needs min")
        if self.op in ("is", "is_not") and self.value is None:
            raise ValueError(f"{self.id}: {self.op} needs a value")
        return self


class RegisterTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Slug
    name_en: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    name_hi: Label = ""
    version: int = Field(default=1, ge=1)  # the server assigns it when a template is saved
    fields: list[FieldDef] = Field(min_length=1, max_length=MAX_FIELDS)
    rules: list[Rule] = Field(default_factory=list, max_length=MAX_RULES)
    confirm_required: bool = True  # a worker always says Haan before a voice entry is saved; not yet switchable

    @field_validator("confirm_required")
    @classmethod
    def always_confirm(cls, value):
        if not value:
            raise ValueError("confirm_required must stay true")
        return value

    @model_validator(mode="after")
    def coherent(self):
        by_key = {f.key: f for f in self.fields}
        if len(by_key) != len(self.fields):
            raise ValueError("field keys must be different")
        if len({r.id for r in self.rules}) != len(self.rules):
            raise ValueError("rule ids must be different")
        for rule in self.rules:
            field = by_key.get(rule.field)
            if field is None:
                raise ValueError(f"rule {rule.id}: unknown field {rule.field}")
            if rule.op in NUMERIC_OPS and field.type != "number":
                raise ValueError(f"rule {rule.id}: {rule.op} needs a number field")
            if rule.op in ("is", "is_not"):
                if field.type == "number" or field.type in ("photo", "qr"):
                    raise ValueError(f"rule {rule.id}: is/is_not needs a choice, text or yes/no field")
                if field.type == "yes_no" and not isinstance(rule.value, bool):
                    raise ValueError(f"rule {rule.id}: compare a yes/no field with true or false")
                if field.type == "choice" and field.choices and rule.value not in {c.value for c in field.choices}:
                    raise ValueError(f"rule {rule.id}: {rule.value!r} is not one of the choices")
        return self

    def field(self, key: str) -> FieldDef | None:
        return next((f for f in self.fields if f.key == key), None)

    def dial_fields(self) -> list[FieldDef]:
        return [f for f in self.fields if f.witness == "dial"]


def first_error(error) -> str:
    """One short sentence from a pydantic ValidationError, for a 422 body."""
    first = error.errors()[0] if error.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", ()))
    message = re.sub(r"^Value error, ", "", first.get("msg", "invalid"))
    return f"{where}: {message}" if where else message
