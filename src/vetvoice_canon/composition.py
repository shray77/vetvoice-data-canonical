from __future__ import annotations

import re

from .model import ConcentrationResult
from .units import (
    clean_text,
    detect_concentration_basis,
    detect_concentration_unit,
    INN_ALIASES,
    is_iu_word,
    is_placeholder_inn,
    last_number_in_token,
    parse_loose_number,
)

# Longest alternatives first so "мг" is not eaten by a shorter token.
_TOKEN_RE = re.compile(
    r"(?P<num>\d+(?:[\s.,]\d+)*)\s*"
    r"(?P<unit>мкг|мг|международных|единиц|ед|iu|me|ed|ме|%|шт)",
    re.IGNORECASE,
)

_KIND_BY_DESIRED = {"iu": "iu_per_ml", "mg": "mg_per_ml", "mcg": "mcg_per_ml"}

# Vitamin INN variants match inflected and typo'd registry forms: «витамина
# А», «витами Д3», «витамина О3», «витамин Е» — the registry writes vitamin
# letters, the calc database says ретинол/холекальциферол/токоферол.
_REGEX_ALIASES: dict[str, str] = {
    "витамин а": r"витами\w*\s+а\b",
    "витамин д3": r"витами\w*\s+(?:д3|о3)",
    "витамин е": r"витами\w*\s+е\b",
}


def _unit_kind(word: str) -> str:
    lowered = clean_text(word).lower()
    if is_iu_word(lowered):
        return "iu"
    if lowered.startswith("мкг"):
        return "mcg"
    if lowered.startswith("мг"):
        return "mg"
    if lowered.startswith(("шт", "таб")):
        return "count"
    return "unknown"


def _inn_variants(inn: str) -> list[str]:
    variants: list[str] = []
    full = clean_text(inn).lower()
    if len(full) >= 4:
        variants.append(full)
    words = re.split(r"[,\s()]+", full)
    for word in words:
        if len(word) >= 4 and word not in variants:
            variants.append(word)
    # Aliases expand from EVERY word, short ones included: «йод» has no
    # >=4 variant of its own, yet its aliases (йодид) are the only way into
    # compositions like «калия йодид».
    for word in [full, *words]:
        for alias in INN_ALIASES.get(word, ()):
            if len(alias) >= 3 and alias not in variants:
                variants.append(alias)
    return variants


def extract_only_concentration(composition: str | None, desired_kind: str) -> ConcentrationResult:
    """Enrich from a composition with exactly one usable concentration token.

    Used when the INN cannot be located in the text at all (vaccines, premixes,
    trade-name-only entries). If several numbers compete, fail closed.
    """
    text = clean_text(composition)
    if not text:
        return ConcentrationResult(issues=("no_composition",))

    lower = text.lower()
    tokens: list[tuple[int, int, float, str, str]] = []
    for match in _TOKEN_RE.finditer(lower):
        raw = match.group("num")
        value = parse_loose_number(raw)
        if value is None:
            value = last_number_in_token(raw)
        if value is None or value <= 0:
            continue
        tokens.append((match.start(), match.end(), value, _unit_kind(match.group("unit")), match.group("unit")))

    if not tokens:
        return ConcentrationResult(issues=("no_number_near_inn",))

    matching = [token for token in tokens if token[3] == desired_kind]
    if len(matching) != 1 or len({token[3] for token in tokens}) > 1:
        return ConcentrationResult(issues=("ambiguous_composition",))

    token = matching[0]
    window = text[max(0, token[0] - 60) : min(len(text), token[1] + 60)]
    # Basis near the token first, then anywhere (long lists put «в 1 мл» far
    # from the last substance).
    admin_unit = detect_concentration_basis(window) or detect_concentration_basis(text)
    if admin_unit is None:
        # An amount without any «в 1 мл / в 1 г» basis is not a
        # concentration — defaulting to per-ml would fabricate one.
        return ConcentrationResult(issues=("no_volume_basis",))
    kind = {
        "iu": "iu_per_g" if admin_unit == "г" else "iu_per_ml",
        "mg": "mg_per_tab" if admin_unit == "шт" else "mg_per_ml",
        "mcg": "mcg_per_ml",
        "count": "mg_per_tab",
    }.get(token[3], "unknown")
    return ConcentrationResult(
        value=token[2],
        kind=kind,
        admin_unit=admin_unit,
        evidence=f"single {token[4]} token, no INN match",
    )


def extract_concentration(
    composition: str | None,
    inn: str | None,
    desired_kind: str,
) -> ConcentrationResult:
    """Find the concentration that belongs to ``inn``.

    Design rule: **fail closed**. If the text is ambiguous — a different
    substance's IU number sits closer to the INN than our own number — the
    function returns ``unknown`` with an issue instead of guessing.
    """
    text = clean_text(composition)
    if not text:
        return ConcentrationResult(issues=("no_composition",))

    lower = text.lower()
    if is_placeholder_inn(inn):
        return ConcentrationResult(issues=("no_inn",))
    variants = _inn_variants(inn or "")
    positions: list[tuple[int, int]] = []
    for variant in variants:
        # Vitamin aliases match inflected registry forms by pattern; every
        # other variant is matched literally.
        pattern = _REGEX_ALIASES.get(variant)
        if pattern is not None:
            for match in re.finditer(pattern, lower):
                positions.append((match.start(), match.end()))
            continue
        for match in re.finditer(r"(?<![а-яёa-z])" + re.escape(variant), lower):
            positions.append((match.start(), match.end()))
    if not positions:
        # Russian compositions inflect the INN: «клавулановую» for
        # «клавулановая», «амоксициллина» for «амоксициллин».
        for variant in variants:
            prefix = variant[:8] if len(variant) >= 8 else variant
            if len(prefix) < 3:
                continue
            for match in re.finditer(r"\b" + re.escape(prefix) + r"[а-яёa-z]*", lower):
                positions.append((match.start(), match.end()))
    if not positions:
        return ConcentrationResult(issues=("inn_not_found",))

    tokens: list[tuple[int, int, float, str, str]] = []
    for match in _TOKEN_RE.finditer(lower):
        raw = match.group("num")
        value = parse_loose_number(raw)
        if value is None:
            value = last_number_in_token(raw)
        if value is None or value <= 0:
            continue
        tokens.append(
            (match.start(), match.end(), value, _unit_kind(match.group("unit")), match.group("unit"))
        )

    candidates: list[tuple[int, tuple[int, int, float, str, str], str]] = []
    for inn_start, inn_end in positions:
        for token in tokens:
            tok_start, tok_end, _, _, _ = token
            if tok_end <= inn_start:
                between = lower[tok_end:inn_start]
                distance = inn_start - tok_end
            elif tok_start >= inn_end:
                between = lower[inn_end:tok_start]
                distance = tok_start - inn_end
            else:
                continue
            # A comma followed by a space separates substances in the registry
            # (numbers inside one value use comma without a space).
            enumeration = between.count(",") >= 2 and bool(re.fullmatch(r"[\s\d,]+", between))
            if ";" in between or (", " in between and not enumeration) or distance > 90:
                continue
            candidates.append((distance, token, between))

    if not candidates:
        return ConcentrationResult(issues=("no_number_near_inn",))

    wanted = [c for c in candidates if c[1][3] == desired_kind]
    if not wanted:
        return ConcentrationResult(
            issues=("unit_mismatch",),
            evidence=f"near INN: {candidates[0][1][2]} {candidates[0][1][4]}",
        )

    distance, token, between = min(wanted, key=lambda c: c[0])
    # Combined products often list several substances with different units.
    # If a foreign unit sits next to the INN, fail closed instead of stealing
    # either number.
    foreign = [
        c
        for c in candidates
        if c[1][3] not in ("unknown", desired_kind)
        and (c[0] <= 15 or c[0] + 5 < distance)
    ]
    if foreign:
        return ConcentrationResult(
            issues=("foreign_substance_near_inn",),
            evidence=f"foreign {foreign[0][1][4]} token near own {token[4]}",
        )

    clause_start = max(0, token[0] - 60)
    clause_end = min(len(text), token[1] + 60)
    clause = text[clause_start:clause_end]
    # Basis near the token first, then anywhere in the composition (long
    # lists: «В 1 мл в качестве действующих веществ содержит: …» puts the
    # basis far from the last substance).
    admin_unit = detect_concentration_basis(clause) or detect_concentration_basis(text)
    if admin_unit is None:
        # A registry amount without a «в 1 мл / в 1 г / в таблетке» basis is
        # not a concentration (spot-on collars: «имидаклоприд - 94,60 мг»;
        # premixes: «ДВ — колистина сульфат 6 000 000 МЕ»). Refuse instead
        # of defaulting to per-ml.
        return ConcentrationResult(issues=("no_volume_basis",))
    # The kind is defined by the token we actually selected, not by other
    # numbers elsewhere in the clause.
    kind = {
        "iu": "iu_per_g" if admin_unit == "г" else "iu_per_ml",
        "mg": "mg_per_tab" if admin_unit == "шт" else "mg_per_ml",
        "mcg": "mcg_per_ml",
        "count": "mg_per_tab",
    }.get(token[3], "unknown")
    if kind == "unknown":
        kind = _KIND_BY_DESIRED.get(desired_kind, "unknown")

    evidence = f"{token[2]:g} {token[4]} near '{inn or ''}'"
    return ConcentrationResult(
        value=token[2],
        kind=kind,
        admin_unit=admin_unit,
        evidence=evidence,
    )
