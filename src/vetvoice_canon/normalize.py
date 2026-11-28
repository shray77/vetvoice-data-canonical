from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable

from .composition import extract_concentration, extract_only_concentration
from .gates import MAX_ML_PER_10KG, MIN_ML_PER_10KG
from .model import CanonicalDrug, SpeciesDose
from .units import (
    clean_text,
    detect_concentration_unit,
    detect_dose_basis,
    detect_dose_kind,
    is_placeholder_inn,
    parse_loose_number,
    species_keys,
)

SOURCE_FILES = {
    "calc": "drugs_calc.json",
    "registry": "drugs_registry.json",
    "dosage": "dosage_database.json",
}
OPTIONAL_SOURCE_FILES = {
    "withdrawal": "advanced/withdrawal_by_product.json",
    "side_effects": "advanced/side_effects.json",
    "protocols": "unofficial_protocols.json",
}
SCHEMA_VERSION = 1


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _source_hash(raw: bytes) -> str:
    """Hash normalized text: Windows checkouts use CRLF, CI uses LF."""
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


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
        hashes[filename] = _source_hash(raw)
        data[key] = json.loads(raw.decode("utf-8"))

    for key, filename in OPTIONAL_SOURCE_FILES.items():
        path = root / filename
        if path.is_file():
            raw = path.read_bytes()
            hashes[filename] = _source_hash(raw)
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


def _dose_from_mapping(
    data: dict[str, Any], prefix: str, use_range: bool = True
) -> tuple[str, float | None, float | None, float | None, str]:
    unit = str(data.get(f"{prefix}_unit") or "")
    notes = " ".join(str(data.get(k) or "") for k in ("notes", "method", "dose_note"))
    # The typed unit field decides the kind; notes only rescue an empty one
    # (Гельминтал С: unit «мл/кг» lost to a note mentioning «мг/кг» — the
    # app dispatches on the unit alone, and so does the canonical layer).
    kind = detect_dose_kind(unit)
    if kind == "unknown":
        kind = detect_dose_kind(notes)
    value = _as_number(data.get(f"{prefix}_per_kg"))
    low = _as_number(data.get(f"{prefix}_min"))
    high = _as_number(data.get(f"{prefix}_max"))
    # 0 means «absent» in this dataset's convention, not a zero dose.
    value = value if value and value > 0 else None
    low = low if low and low > 0 else None
    high = high if high and high > 0 else None
    # Range midpoint only for species rows — the app never uses the top-level
    # range as a dose (calculateDose keeps actualDosePerKg = dosePerKg).
    if use_range and value is None and low is not None and high is not None:
        value = (low + high) / 2
    return kind, value, low, high, unit


def _walk_dosages(node: Any, inn: str = "") -> Iterable[tuple[str, str, dict[str, Any]]]:
    """DEPRECATED — kept only as a thin wrapper for external callers.

    The real traversal is :func:`_iter_dosage_entries`; this walker used to
    yield «dosages» (the JSON key) as the INN for every entry, so nothing
    ever matched and the enricher was dead code.
    """
    yield from _iter_dosage_entries(node)


def _iter_dosage_entries(node: Any) -> Iterable[tuple[str, str, dict[str, Any]]]:
    """Yield ``(inn, species, dose_mapping)`` from the dosage database.

    The real layout is ``{"meta": ..., "dosages": {inn: {species: {...}}}}``;
    a bare ``{inn: {...}}`` and a species-level mapping without the wrapper
    are accepted too (fixtures, future schema tweaks).
    """
    dose_keys = {"dose_mg_kg", "dose_iu_kg", "dose_mcg_kg", "dose_ml_kg"}
    if not isinstance(node, dict):
        return
    subtree = node.get("dosages") if isinstance(node.get("dosages"), dict) else node
    for inn, species_map in subtree.items():
        if not isinstance(species_map, dict):
            continue
        if dose_keys.intersection(species_map):
            # A dose mapping directly under the INN — no species level.
            yield str(inn), "", species_map
            continue
        for species, mapping in species_map.items():
            if isinstance(mapping, dict) and dose_keys.intersection(mapping):
                yield str(inn), str(species), mapping


def _norm_product_name(name: str) -> str:
    """Trade name normalized for exact joins: lowercase, ®/™ and punctuation out."""
    lowered = clean_text(name).lower().replace("®", "").replace("™", "")
    return re.sub(r"[^\w\s]+", " ", lowered).strip()


def _index_registry(
    registry: dict[str, Any],
) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    """INN -> (composition, registry_inn) plus a trade-name index.

    The INN index keeps the matched entry's own INN so the join can verify
    it resolved to the same product family, not a product sharing one token.
    """
    index: dict[str, tuple[str, str]] = {}
    names: dict[str, str] = {}
    for drug in registry.get("drugs", []):
        inn = clean_text(drug.get("inn"))
        composition = clean_text(drug.get("composition"))
        if not composition:
            continue
        if inn:
            index[inn.lower()] = (composition, inn)
            first = re.split(r"[,\s]+", inn.lower())[0]
            if len(first) >= 4:
                index.setdefault(first, (composition, inn))
        trade = clean_text(drug.get("trade_name"))
        if trade:
            names.setdefault(_norm_product_name(trade), composition)
    return index, names


def _same_substance_set(calc_inn: str, registry_inn: str) -> bool:
    """Same substance combination up to inflection (7-char token prefixes)."""
    first = {t[:7] for t in _tokens(calc_inn)}
    second = {t[:7] for t in _tokens(registry_inn)}
    return bool(first) and bool(second) and first == second


def _index_dosage(dosage: Any) -> dict[str, dict[str, dict[str, Any]]]:
    """INN -> {species: dose_mapping}; the first INN word indexes too."""
    index: dict[str, dict[str, dict[str, Any]]] = {}
    for inn, species, data in _iter_dosage_entries(dosage):
        normalized = clean_text(inn).lower()
        if not normalized:
            continue
        index.setdefault(normalized, {})[species] = data
        first = re.split(r"[,\s]+", normalized)[0]
        if len(first) >= 4:
            index.setdefault(first, {})[species] = data
    return index


def _tokens(name: str) -> set[str]:
    return {token for token in re.split(r"[,\s()+/;]+", clean_text(name).lower()) if len(token) >= 4}


def match_key(index: dict[str, Any], name: str) -> str | None:
    """Resolve a combined INN to an index key by exact, token, then overlap match."""
    normalized = clean_text(name).lower()
    if normalized in index:
        return normalized
    tokens = _tokens(name)
    # Sorted: set order depends on PYTHONHASHSEED — an unsorted loop made
    # the canonical output flaky across processes (and broke `check`:
    # АЙСИДИВИТ resolved to a different substance per run).
    for token in sorted(tokens):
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


def _registry_composition(
    index: dict[str, tuple[str, str]],
    name_index: dict[str, str],
    inn: str,
    product_name: str,
) -> tuple[str, str]:
    """Same product first (trade name), then an equal-substance-set INN join.

    A single shared token is NOT enough: Триспазвит («ретинол, кальциферол,
    токоферол») used to inherit Тривит's («ретинол, колекальциферол,
    альфа-токоферол») composition through «ретинол» and mine a foreign
    concentration. Only exact names or matching substance sets pass.
    """
    name_key = _norm_product_name(product_name)
    if name_key and name_key in name_index:
        return name_index[name_key], inn
    key = match_key(index, inn)
    if key is None:
        return "", inn
    composition, registry_inn = index[key]
    if not _same_substance_set(inn, registry_inn):
        return "", registry_inn
    return composition, registry_inn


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


def _index_side_effects(db: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Substance name -> side-effects entry (advanced/side_effects.json)."""
    index: dict[str, dict[str, Any]] = {}
    for entry in (db or {}).get("drugs", []):
        substance = clean_text(entry.get("drug")).lower()
        if substance:
            index.setdefault(substance, entry)
    return index


def _side_effects_for(
    inn: str, index: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Substance-level side effects for a whole-INN or single INN token."""
    matched: list[dict[str, Any]] = []
    lowered = clean_text(inn).lower()
    for key in sorted(index):
        if key == lowered or key in _tokens(inn):
            effects = index[key].get("side_effects") or []
            matched.extend(effects[:6])
    return matched


def _index_protocols(db: dict[str, Any] | None) -> dict[str, list[dict[str, Any]]]:
    """unofficial_protocols.json: INN tokens, whole names and trade names."""
    index: dict[str, list[dict[str, Any]]] = {}
    for record in (db or {}).get("records", []):
        inn_key = clean_text(record.get("drug_name_inn")).lower()
        if not inn_key:
            continue
        index.setdefault(inn_key, []).append(record)
        for token in sorted(_tokens(inn_key)):
            index.setdefault(token, []).append(record)
        for trade in record.get("trade_names") or []:
            trade_key = clean_text(str(trade)).lower()
            if trade_key:
                index.setdefault(trade_key, []).append(record)
    return index


def _protocols_for(
    inn: str, name: str, index: dict[str, list[dict[str, Any]]]
) -> list[dict[str, Any]]:
    matched: dict[int, dict[str, Any]] = {}
    keys = [clean_text(inn).lower(), _norm_product_name(name)]
    keys.extend(sorted(_tokens(inn)))
    for key in keys:
        for record in index.get(key, []):
            matched[id(record)] = record
    return [
        {
            "name": clean_text(record.get("drug_name_inn")),
            "description": clean_text(record.get("description"))[:300],
        }
        for record in list(matched.values())[:3]
    ]


def _dose_from_dosage_mapping(data: dict[str, Any]) -> tuple[str, float | None]:
    """(kind, value) from a dosage_database species mapping.

    Curated IU beats mg: the dosage database is hand-checked, so
    ``dose_iu_kg`` wins over an mg value even if both exist.
    """
    for key, kind in (
        ("dose_iu_kg", "iu"),
        ("dose_mcg_kg", "mcg"),
        ("dose_mg_kg", "mg"),
        ("dose_ml_kg", "ml"),
    ):
        value = _as_number(data.get(key))
        if value is not None and value > 0:
            return kind, value
    return "unknown", None


_DOSAGE_UNIT_BY_KIND = {
    "iu": "МЕ/кг",
    "mcg": "мкг/кг",
    "mg": "мг/кг",
    "ml": "мл/кг",
}


def _extract_for_any_inn(composition: str, inn: str, dose_kind: str):
    """Try every INN component; combined products list several substances."""
    # Sorted tokens: set iteration order depends on PYTHONHASHSEED, and the
    # candidate order decides which failure ends up in `issues`.
    candidates = [inn] + [token for token in sorted(_tokens(inn)) if len(token) >= 4]
    best = None
    failure = None
    for candidate in candidates:
        result = extract_concentration(composition, candidate, dose_kind)
        if result.value is not None and not result.issues:
            return result
        if result.value is not None and best is None:
            best = result
        # Keep the most informative failure: unit_mismatch /
        # foreign_substance_near_inn assume the INN was located at all,
        # unlike a blind inn_not_found from the last combined-INN candidate
        # (Максиклавир reported inn_not_found even when its амоксициллин
        # token WAS found — just without a matching unit nearby).
        if failure is None or (
            "inn_not_found" in failure.issues
            and "inn_not_found" not in result.issues
        ):
            failure = result
    return best or failure or extract_concentration(composition, inn, dose_kind)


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
        if kind in ("unknown", "iu_per_ml", "iu_per_g") and re.search(
            r"\bме\b|\bme\b|\biu\b|\bед\b|\bed\b", lowered
        ):
            if dose_kind == "iu":
                # Both sides are in IU units: the app's B-4 transfer is
                # legitimate here (Оридэрмил: 10 МЕ/кг ÷ 10 МЕ/мл). Plausibility
                # gates still catch a wrong number (Интроцил: 50 000 МЕ/кг ÷
                # «50» → 10 000 мл → implausible_volume conflict).
                return value, "iu_per_ml", "calc", "мл", ["b4_unit_transfer"], conc_text
            # mg-valued field under an IU label with an mg dose: the B-4
            # poisoning case — the app shows «по инструкции», the canonical
            # layer marks the conflict explicitly.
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


def _compute_volume(
    dose_kind: str,
    dose_value: float | None,
    dose_basis: str,
    conc_kind: str,
    conc_value: float | None,
) -> tuple[float | None, str]:
    """Per-kg volume from the dose and the concentration.

    Mirrors CalcDrug.calculateDose dispatch: feed doses have no volume at
    all, per-animal doses never scale with weight, мл/кг doses ARE the
    volume, and a мкг/кг dose divides by a мг/мл concentration after /1000
    (Регостенол: 0.96 мкг/кг ÷ 0.25 мг/мл — without the branch the app gave
    «1920 мл» instead of 1.92 мл).
    """
    if dose_value is None:
        return None, "мл"
    if dose_basis == "per_feed":
        return None, "мл"
    if dose_basis == "per_animal":
        return None, "мл"
    if dose_kind == "ml":
        return dose_value, "мл"
    if conc_value is None or conc_value <= 0:
        return None, "мл"
    if dose_kind == "mg" and conc_kind == "mg_per_ml":
        return dose_value / conc_value, "мл"
    if dose_kind == "mcg" and conc_kind == "mcg_per_ml":
        return dose_value / conc_value, "мл"
    if dose_kind == "mcg" and conc_kind == "mg_per_ml":
        return dose_value / 1000 / conc_value, "мл"
    if dose_kind == "iu" and conc_kind == "iu_per_ml":
        return dose_value / conc_value, "мл"
    if dose_kind == "iu" and conc_kind == "iu_per_g":
        return dose_value / conc_value, "г"
    return None, "мл"


def _canonical_from_calc(
    calc: dict[str, Any],
    registry_index: dict[str, tuple[str, str]],
    registry_names: dict[str, str],
    dosage_index: dict[str, dict[str, dict[str, Any]]],
    withdrawal_index: dict[str, dict[str, Any]],
    side_effects_index: dict[str, dict[str, Any]],
    protocols_index: dict[str, list[dict[str, Any]]],
) -> CanonicalDrug:
    name = str(calc.get("name") or "")
    inn = clean_text(calc.get("inn"))

    kind, value, low, high, unit = _dose_from_mapping(calc, "dose", use_range=False)
    issues: list[str] = []
    species_list = [str(s) for s in calc.get("animals") or []]
    # Feed doses («мг/кг корма», ppm) have no volume: the app shows «по
    # инструкции», the canonical layer refuses to compute one too.
    dose_basis = detect_dose_basis(unit)
    if kind == "fixed":
        dose_basis = "per_animal"
    if dose_basis == "per_feed":
        issues.append("feed_basis_dose")

    # Species-level doses from the curated dosage database. The skeleton's
    # walker yielded «dosages» (the JSON key) as the INN for every entry, so
    # this enricher was dead code; species-aware matching revives it — the
    # oxytocin trap («dose_mg_kg: 30» + note «Доза в МЕ!») now flows as a
    # per-species IU dose with an issue marker instead of a silent mg value.
    #
    # Only a WHOLE-INN match enriches. A combined product matched by one
    # token used to inherit that token's species doses and IU-note marker
    # (АЙСИДИВИТ = АСД + ретинол + токоферол relabeled its own 7.75 мг/кг
    # into IU through токоферол's «10-20 МЕ/кг» note) — per-token matches
    # now enrich nothing.
    dosage_entry = None
    if not is_placeholder_inn(inn):
        dosage_key = match_key(dosage_index, inn)
        if dosage_key is not None and dosage_key == clean_text(inn).lower():
            entry = dosage_index.get(dosage_key)
            if isinstance(entry, dict):
                dosage_entry = entry
    iu_values: list[float] = []
    note_marked = False
    dosage_species: list[SpeciesDose] = []
    if dosage_entry:
        for ru_species in species_list:
            for key in species_keys(ru_species):
                data = dosage_entry.get(key)
                if not isinstance(data, dict) or not data:
                    continue
                s_kind, s_value = _dose_from_dosage_mapping(data)
                notes = clean_text(data.get("notes"))
                if s_kind == "mg" and detect_dose_kind(notes) == "iu":
                    # «Доза в МЕ!» — an mg-labeled value is really IU.
                    s_kind = "iu"
                    note_marked = True
                if s_kind != "unknown" or s_value is not None:
                    dosage_species.append(
                        SpeciesDose(
                            ru_species,
                            s_kind,
                            s_value,
                            None,
                            None,
                            _DOSAGE_UNIT_BY_KIND.get(s_kind, ""),
                        )
                    )
                if s_kind == "iu" and s_value is not None:
                    iu_values.append(s_value)
                break

    # Top level stays conservative: a per-animal own dose is never
    # reinterpreted per kg, and a species disagreement never collapses
    # into one number.
    per_animal_own = dose_basis == "per_animal"
    if note_marked:
        issues.append("dose_unit_from_notes")
    if not per_animal_own:
        if value is not None and kind in ("mg", "mcg") and note_marked:
            # Mislabeled own dose: the substance database says the unit is
            # IU — keep the product number, fix the unit kind.
            kind, low, high = "iu", None, None
        elif value is None and kind in ("unknown", "iu") and iu_values:
            kind, low, high = "iu", None, None
            if len(set(iu_values)) == 1:
                value = iu_values[0]
            else:
                issues.append("dose_conflicts_across_species")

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

    # Dosage-database species doses join the product's own ones; a product's
    # animal_specific row always wins over the INN-generic database.
    seen_species = {d.species for d in species_doses}
    for dose in dosage_species:
        if dose.species not in seen_species:
            species_doses.append(dose)

    # Registry composition mining feeds per-kg volume math only: for
    # fixed/count doses there is nothing to divide, and a placeholder INN
    # cannot be located in any composition. Both paths used to flood the
    # report with blind inn_not_found noise (1281 fixed-dose + 35
    # placeholder records out of the skeleton's 1330).
    if kind in ("mg", "mcg", "iu", "ml") and not is_placeholder_inn(inn):
        composition, registry_inn = _registry_composition(registry_index, registry_names, inn, name)
    else:
        composition, registry_inn = "", inn
        if is_placeholder_inn(inn):
            issues.append("no_inn")
    conc_value, conc_kind, conc_source, admin, conc_issues, conc_text = _resolve_concentration(
        calc, composition, registry_inn, kind
    )
    issues.extend(conc_issues)

    withdrawal = match_index(withdrawal_index, inn)
    if withdrawal is None:
        withdrawal = match_index(withdrawal_index, name)
    withdrawal_data = dict(withdrawal) if isinstance(withdrawal, dict) else {}

    side_effects = _side_effects_for(inn, side_effects_index)
    protocols = _protocols_for(inn, name, protocols_index)

    volume, volume_unit = _compute_volume(kind, value, dose_basis, conc_kind, conc_value)
    volume_10kg = volume * 10 if volume is not None else None

    if "concentration_unit_iu_but_kind_mg" in issues:
        status = "conflict"
    elif kind == "unknown" or conc_kind == "unknown" or volume is None:
        status = "unknown"
    else:
        status = "ok"

    # Implausible volume is visible on the record itself, not only in the
    # CI gate log (Таблетки кобальта хлорида: 80 мг/кг ÷ 0.04 мг/мл =
    # 20 000 мл на 10 кг — a consumer must not trust «ok» there).
    if volume_10kg is not None and (
        volume_10kg > MAX_ML_PER_10KG or 0 < volume_10kg < MIN_ML_PER_10KG
    ):
        status = "conflict"
        issues.append("implausible_volume")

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
        dose_basis=dose_basis,
        concentration_kind=conc_kind,
        concentration_value=conc_value,
        concentration_source=conc_source,
        concentration_text=conc_text,
        admin_unit=volume_unit,
        volume_per_kg=volume,
        volume_10kg=volume_10kg,
        species_doses=species_doses,
        side_effects=side_effects,
        unofficial_protocols=protocols,
        withdrawal=withdrawal_data,
        status=status,
        issues=issues,
    )


def normalize_all(sources: dict[str, Any], limit: int | None = None) -> list[CanonicalDrug]:
    calc_records = sources["calc"].get("drugs_calc") or []
    registry_index, registry_names = _index_registry(sources["registry"])
    dosage_index = _index_dosage(sources["dosage"])
    withdrawal_index = _index_withdrawal(sources.get("withdrawal"))
    side_effects_index = _index_side_effects(sources.get("side_effects"))
    protocols_index = _index_protocols(sources.get("protocols"))

    result: list[CanonicalDrug] = []
    for calc in calc_records:
        if limit is not None and len(result) >= limit:
            break
        result.append(
            _canonical_from_calc(
                calc,
                registry_index,
                registry_names,
                dosage_index,
                withdrawal_index,
                side_effects_index,
                protocols_index,
            )
        )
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
