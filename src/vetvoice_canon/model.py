from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


DOSE_KINDS = ("mg", "mcg", "iu", "ml", "count", "fixed", "unknown")
# On what the dose_value is expressed: per kg of body weight, per animal
# («мл/животное», «МЕ/животное», fixed texts), per kg of FEED (ppm — volume
# does not exist, the app shows «по инструкции»), or none (fixed/unknown).
DOSE_BASES = ("per_kg", "per_animal", "per_feed", "none")
CONC_KINDS = (
    "mg_per_ml",
    "mcg_per_ml",
    "iu_per_ml",
    "iu_per_g",
    "mg_per_tab",
    "percent",
    "none",
    "unknown",
    "conflict",
)


@dataclass(frozen=True)
class ConcentrationResult:
    value: float | None = None
    kind: str = "unknown"
    admin_unit: str = "мл"
    evidence: str = ""
    issues: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "kind": self.kind,
            "admin_unit": self.admin_unit,
            "evidence": self.evidence,
            "issues": list(self.issues),
        }


@dataclass(frozen=True)
class Issue:
    severity: str  # ERROR | WARN
    code: str
    drug_id: int | str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def __str__(self) -> str:
        return f"[{self.severity}] {self.code} id={self.drug_id}: {self.message}"


@dataclass
class SpeciesDose:
    species: str
    dose_kind: str
    dose_value: float | None
    dose_min: float | None = None
    dose_max: float | None = None
    dose_unit: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v not in (None, "")}


@dataclass
class CanonicalDrug:
    id: int
    name: str
    inn: str
    form: str = ""
    species: list[str] = field(default_factory=list)
    dose_kind: str = "unknown"
    dose_value: float | None = None
    dose_min: float | None = None
    dose_max: float | None = None
    dose_unit: str = ""
    dose_basis: str = "per_kg"  # per_kg | per_animal | per_feed | none
    concentration_kind: str = "unknown"
    concentration_value: float | None = None
    concentration_source: str = ""  # calc | registry | none
    concentration_text: str = ""
    admin_unit: str = "мл"
    volume_per_kg: float | None = None
    volume_10kg: float | None = None
    species_doses: list[SpeciesDose] = field(default_factory=list)
    side_effects: list[dict[str, Any]] = field(default_factory=list)
    unofficial_protocols: list[dict[str, Any]] = field(default_factory=list)
    withdrawal: dict[str, Any] = field(default_factory=dict)
    status: str = "unknown"  # ok | unknown | conflict
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["species_doses"] = [d.to_dict() for d in self.species_doses]
        # Keep nulls explicitly: an absent key and a null value mean different
        # things to downstream consumers and to the deterministic `check`.
        return data
