"""The factory pack: one JSON file that describes a whole client factory. See docs/factory-pack.md.

Every model forbids unknown keys, so a typo in a pack is an error with a path, never silently ignored.
"""
from typing import Annotated, Any, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..registers.template import Slug, Word

PACK_VERSION = 1
MAX_BYTES = 1_000_000  # 1 MB per file
MAX_REGISTERS = 50
MAX_STATIONS = 500
MAX_PEOPLE = 500
MAX_VOCABULARY = 2000

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Hindi = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]
Person = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PackFactory(Strict):
    name: Name
    name_hi: Hindi = ""
    shifts: list[Annotated[str, StringConstraints(min_length=1, max_length=20)]] = Field(default_factory=list, max_length=10)


class FieldOverride(Strict):
    """The only things a pack may change on a template field."""
    label_en: Optional[Annotated[str, StringConstraints(min_length=1, max_length=80)]] = None
    label_hi: Optional[Hindi] = None
    unit: Optional[Annotated[str, StringConstraints(max_length=20)]] = None
    unit_hi: Optional[Annotated[str, StringConstraints(max_length=20)]] = None
    min: Optional[float] = None
    max: Optional[float] = None
    required: Optional[bool] = None
    integer: Optional[bool] = None
    tolerance: Optional[float] = Field(default=None, ge=0)
    dial_hint: Optional[Annotated[str, StringConstraints(max_length=600)]] = None
    add_spoken_aliases: list[Word] = Field(default_factory=list, max_length=20)
    add_spoken_units: list[Word] = Field(default_factory=list, max_length=20)


class RuleOverride(Strict):
    min: Optional[float] = None
    max: Optional[float] = None
    value: Optional[str | bool] = None
    action: Optional[str] = None
    message_en: Optional[Hindi] = None
    message_hi: Optional[Hindi] = None


class PackRegister(Strict):
    id: Slug
    from_template: Optional[str] = None
    template: Optional[dict[str, Any]] = None  # a full RegisterTemplate, checked by the register engine
    name_en: Optional[Name] = None
    name_hi: Optional[Hindi] = None
    field_overrides: dict[str, FieldOverride] = Field(default_factory=dict)
    remove_fields: list[str] = Field(default_factory=list)
    add_fields: list[dict[str, Any]] = Field(default_factory=list)  # full FieldDef objects, checked by the engine
    rule_overrides: dict[str, RuleOverride] = Field(default_factory=dict)
    remove_rules: list[str] = Field(default_factory=list)
    add_rules: list[dict[str, Any]] = Field(default_factory=list)


class PackMachine(Strict):
    name: Name
    name_hi: Hindi = ""


class PackStation(Strict):
    id: Slug
    name: Name
    name_hi: Hindi = ""
    machines: list[PackMachine] = Field(default_factory=list, max_length=60)
    registers: list[Slug] = Field(min_length=1, max_length=20)


class PackPerson(Strict):
    role: str = Field(pattern=r"^(worker|supervisor)$")
    name: Person
    email: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=254)]] = None


class PackWord(Strict):
    register: Slug
    field: Slug
    value: Annotated[str, StringConstraints(max_length=60)] = ""
    phrase: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class PackSettings(Strict):
    audio_consent: Optional[bool] = None
    retention_days: Optional[int] = Field(default=None, ge=1, le=365)


class FactoryPack(Strict):
    pack_version: int
    factory: PackFactory
    registers: list[PackRegister] = Field(default_factory=list, max_length=MAX_REGISTERS)
    stations: list[PackStation] = Field(default_factory=list, max_length=MAX_STATIONS)
    people: list[PackPerson] = Field(default_factory=list, max_length=MAX_PEOPLE)
    vocabulary: list[PackWord] = Field(default_factory=list, max_length=MAX_VOCABULARY)
    settings: PackSettings = Field(default_factory=PackSettings)
