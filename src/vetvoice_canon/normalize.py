from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable

from .composition import extract_concentration, extract_only_concentration
from .model import CanonicalDrug, SpeciesDose
from .units import clean_text, detect_concentration_unit, detect_dose_kind, parse_loose_number

SOURCE_FILES = {
    "calc": "drugs_calc.json",
    "registry": "drugs_registry.json",
    "dosage": "dosage_database.json",
}
OPTIONAL_SOURCE_FILES = {
    "withdrawal": "advanced/withdrawal_by_product.json",
}
SCHEMA_VERSION = 1


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_sources(source_dir: str | Path) -> dict[str, Any]:
    """Load raw VetVoice assets and record their hashes for reproducibility."""
    root = Path(source_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"source directory not found: {root}")

    data: dict[str, Any] = {}
    hashes: dict[str, str] = {}
    for key, filename in SOURCE_FILES.items():
        path = root / filename
        if not path.is_file():
            raise FileNotFoundError(f"missing required source: {path}")
        raw = path.read_bytes()
        hashes[filename] = hashlib.sha256(raw).hexdigest()
        data[key] = json.loads(raw.decode("utf-8"))

    for key, filename in OPTIONAL_SOURCE_FILES.items():
        path = root / filename
        if path.is_file():
            raw = path.read_bytes()
            hashes[filename] = hashlib.sha256(raw).hexdigest()
            data[key] = json.loads(raw.decode("utf-8"))
        else:
            data[key] = None

    data["_hashes"] = hashes
    return data


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        return parse_loose_number(value)
    return None


def _dose_from_mapping(data: dict[str, Any], prefix: str) -> tuple[str, float | None, float | None, float | None, str]:
    unit = str(data.get(f"{prefix}_unit") or "")
    notes = " ".join(str(data.get(k) or "") for k in ("notes", "method", "dose_note"))
    kind = detect_dose_kind(unit, notes)
    value = _as_number(data.get(f"{prefix}_per_kg"))
    low = _as_number(data.get(f"{prefix}_min"))
    high = _as_number(data.get(f"{prefix}_max"))
    if value is None and low is not None and high is not None:
        value = (low + high) / 2
    return kind, value, low, high, unit


def _walk_dosages(node: Any, inn: str = "") -> Iterable[tuple[str, str, dict[str, Any]]]:
    dose_keys = {"dose_mg_kg", "dose_iu_kg", "dose_mcg_kg", "dose_ml_kg"}
    if isinstance(node, dict):
        if dose_keys.intersection(node):
            yield inn, "", node
            return
        for key, value in node.items():
            next_inn = inn or str(key)
            yield from _walk_dosages(value, next_inn)
    elif isinstance(node, list):
        for value in node:
            yield from _walk_dosages(value, inn)


def _index_registry(registry: dict[str, Any]) -> dict[str, str]:
    index: dict[str, str] = {}
    for drug in registry.get("drugs", []):
        inn = clean_text(drug.get("inn"))
        composition = clean_text(drug.get("composition"))
        if not inn or not composition:
            continue
        index[inn.lower()] = composition
        first = re.split(r"[,\s]+", inn.lower())[0]
        if len(first) >= 4:
            index.setdefault(first, composition)
    return index


def _index_dosage(dosage: Any) -> dict[str, dict[str, dict[str, Any]]]:
    index: dict[str, dict[str, dict[str, Any]]] = {}
    for inn, _, data in _walk_dosages(dosage):
        normalized = clean_text(inn).lower()
        if not normalized:
            continue
        first = re.split(r"[,\s]+", normalized)[0]
        index.setdefault(normalized, {})["_"] = data
        if len(first) >= 4:
            index.setdefault(first, {})["_"] = data
    return index


def _tokens(name: str) -> set[str]:
    return {token for token in re.split(r"[,\s()+/;]+", clean_text(name).lower()) if len(token) >= 4}


def match_key(index: dict[str, Any], name: str) -> str | None:
    """Resolve a combined INN to an index key by exact, token, then overlap match."""
    normalized = clean_text(name).lower()
    if normalized in index:
        return normalized
    tokens = _tokens(name)
    for token in tokens:
        if token in index:
            return token
    if not tokens:
        return None
    best_key = None
    best_score = 0.0
    for key in index:
        key_tokens = _tokens(key)
        if not key_tokens:
            continue
        score = len(tokens & key_tokens) / len(tokens | key_tokens)
        if score > best_score:
            best_key, best_score = key, score
    return best_key if best_key and best_score >= 0.4 else None


def match_index(index: dict[str, Any], name: str) -> Any:
    key = match_key(index, name)
    return index[key] if key is not None else None


def _registry_composition(index: dict[str, str], inn: str) -> tuple[str, str]:
    key = match_key(index, inn)
    if key is None:
        return "", inn
    return index[key], key


def _dosage_for_inn(index: dict[str, dict[str, dict[str, Any]]], inn: str) -> dict[str, Any] | None:
    entry = match_index(index, inn)
    return entry.get("_") if isinstance(entry, dict) else None


def _index_withdrawal(withdrawal: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for entry in (withdrawal or {}).get("drugs", []):
        inn = clean_text(entry.get("inn"))
        if not inn:
            continue
        normalized = inn.lower()
        index[normalized] = {
            "products": entry.get("products") or {},
            "notes": clean_text(entry.get("notes")),
        }
        for token in _tokens(inn):
            index.setdefault(token, index[normalized])
    return index


def _extract_for_any_inn(composition: str, inn: str, dose_kind: str):
    """Try every INN component; combined products list several substances."""
    candidates = [inn] + [token for token in _tokens(inn) if len(token) >= 4]
    best = None
    last = None
    for candidate in candidates:
        result = extract_concentration(composition, candidate, dose_kind)
        last = result
        if result.value is not None and not result.issues:
            return result
        if result.value is not None and best is None:
            best = result
    return best or last or extract_concentration(composition, inn, dose_kind)


def _resolve_concentration(
    calc: dict[str, Any],
    registry_composition: str,
    inn: str,
    dose_kind: str,
) -> tuple[float | None, str, str, str, list[str], str]:
    """Return value, kind, source, admin_unit, issues, text."""
    issues: list[str] = []
    conc_text = str(calc.get("concentration_text") or clean_text(registry_composition))[:500]

    me = _as_number(calc.get("concentration_me"))
    if me and me > 0:
        return me, "iu_per_ml", "calc", "мл", issues, conc_text

    value = _as_number(calc.get("concentration"))
    unit = str(calc.get("concentration_unit") or "")
    if value and value > 0:
        kind, admin = detect_concentration_unit(unit)
        lowered = clean_text(unit).lower()
        if kind in ("unknown", "iu_per_ml", "iu_per_g") and re.search(r"\bме\b|\biu\b|\bed\b", lowered):
            # mg-valued field under an IU label: this is the B-4 poisoning case.
            return value, "conflict", "calc", admin, ["concentration_unit_iu_but_kind_mg"], conc_text
        if kind == "unknown":
            kind = "mg_per_ml"
        return value, kind, "calc", admin, issues, conc_text

    if registry_composition:
        extracted = _extract_for_any_inn(registry_composition, inn, dose_kind)
        if extracted.value is None:
            fallback = extract_only_concentration(registry_composition, dose_kind)
            if fallback.value is not None and fallback.value > 0:
                return fallback.value, fallback.kind, "registry-single", fallback.admin_unit, issues, conc_text
        issues.extend(extracted.issues)
        if extracted.value is not None and extracted.value > 0:
            return extracted.value, extracted.kind, "registry", extracted.admin_unit, issues, conc_text

    return None, "unknown", "none", "мл", issues, conc_text


def _compute_volume(dose_kind: str, dose_value: float | None, conc_kind: str, conc_value: float | None) -> tuple[float | None, str]:
    if dose_value is None or conc_value is None or conc_value <= 0:
        return None, "мл"
    if dose_kind == "mg" and conc_kind == "mg_per_ml":
        return dose_value / conc_value, "мл"
    if dose_kind == "mcg" and conc_kind == "mcg_per_ml":
        return dose_value / conc_value, "мл"
    if dose_kind == "iu" and conc_kind == "iu_per_ml":
        return dose_value / conc_value, "мл"
    if dose_kind == "iu" and conc_kind == "iu_per_g":
        return dose_value / conc_value, "г"
    return None, "мл"


def _canonical_from_calc(
    calc: dict[str, Any],
    registry_index: dict[str, str],
    dosage_index: dict[str, dict[str, dict[str, Any]]],
    withdrawal_index: dict[str, dict[str, Any]],
) -> CanonicalDrug:
    name = str(calc.get("name") or "")
    inn = clean_text(calc.get("inn"))

    kind, value, low, high, unit = _dose_from_mapping(calc, "dose")
    issues: list[str] = []

    from_dosage = _dosage_for_inn(dosage_index, inn)
    if from_dosage:
        notes = clean_text(from_dosage.get("notes"))
        iu_value = _as_number(from_dosage.get("dose_iu_kg"))
        mg_value = _as_number(from_dosage.get("dose_mg_kg"))
        if iu_value and iu_value > 0:
            kind, value = "iu", iu_value
            low = high = None
        elif mg_value and mg_value > 0 and detect_dose_kind(notes) == "iu":
            kind, value = "iu", mg_value
            low = high = None
            issues.append("dose_unit_from_notes")

    species_doses: list[SpeciesDose] = []
    for species, data in (calc.get("animal_specific") or {}).items():
        if not isinstance(data, dict):
            continue
        s_kind, s_value, s_low, s_high, s_unit = _dose_from_mapping(data, "dose")
        if s_kind == "unknown" and s_value is None and not data.get("fixed_dose"):
            continue
        species_doses.append(
            SpeciesDose(str(species), s_kind, s_value, s_low, s_high, s_unit or str(data.get("dose_unit") or ""))
        )

    composition, registry_inn = _registry_composition(registry_index, inn)
    conc_value, conc_kind, conc_source, admin, conc_issues, conc_text = _resolve_concentration(
        calc, composition, registry_inn, kind
    )
    issues.extend(conc_issues)

    withdrawal = match_index(withdrawal_index, inn)
    if withdrawal is None:
        withdrawal = match_index(withdrawal_index, name)
    withdrawal_data = dict(withdrawal) if isinstance(withdrawal, dict) else {}

    volume, volume_unit = _compute_volume(kind, value, conc_kind, conc_value)
    volume_10kg = volume * 10 if volume is not None else None

    if "concentration_unit_iu_but_kind_mg" in issues:
        status = "conflict"
    elif kind == "unknown" or conc_kind == "unknown" or volume is None:
        status = "unknown"
    else:
        status = "ok"

    return CanonicalDrug(
        id=int(calc.get("id") or 0),
        name=name,
        inn=inn,
        form=str(calc.get("form") or ""),
        species=[str(s) for s in calc.get("animals") or []],
        dose_kind=kind,
        dose_value=value,
        dose_min=low,
        dose_max=high,
        dose_unit=unit,
        concentration_kind=conc_kind,
        concentration_value=conc_value,
        concentration_source=conc_source,
        concentration_text=conc_text,
        admin_unit=volume_unit,
        volume_per_kg=volume,
        volume_10kg=volume_10kg,
        species_doses=species_doses,
        withdrawal=withdrawal_data,
        status=status,
        issues=issues,
    )


def normalize_all(sources: dict[str, Any], limit: int | None = None) -> list[CanonicalDrug]:
    calc_records = sources["calc"].get("drugs_calc") or []
    registry_index = _index_registry(sources["registry"])
    dosage_index = _index_dosage(sources["dosage"])
    withdrawal_index = _index_withdrawal(sources.get("withdrawal"))

    result: list[CanonicalDrug] = []
    for calc in calc_records:
        if limit is not None and len(result) >= limit:
            break
        result.append(_canonical_from_calc(calc, registry_index, dosage_index, withdrawal_index))
    return result


def canonical_document(records: list[CanonicalDrug], hashes: dict[str, str]) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "source_sha256": hashes,
        "records": [record.to_dict() for record in records],
    }


def dumps_canonical(document: dict[str, Any]) -> str:
    return json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def write_canonical(document: dict[str, Any], out_dir: str | Path) -> Path:
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "drugs_canonical.json"
    path.write_text(dumps_canonical(document), encoding="utf-8")
    return path


def read_canonical(path: str | Path) -> dict[str, Any]:
    return _read_json(Path(path))


def generate_document(source_dir: str | Path, limit: int | None = None) -> dict[str, Any]:
    sources = load_sources(source_dir)
    records = normalize_all(sources, limit=limit)
    return canonical_document(records, sources["_hashes"])
