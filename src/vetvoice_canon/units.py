from __future__ import annotations

import re

# Unicode spaces that appear in real Russian drug registry text.
_UNBREAKABLE = "\u00a0\u202f\u2009\u2060\u200b"


def clean_text(value: str | None) -> str:
    """Normalize exotic spaces and whitespace runs without changing meaning."""
    if not value:
        return ""
    for char in _UNBREAKABLE:
        value = value.replace(char, " ")
    return re.sub(r"\s+", " ", value).strip()


def parse_loose_number(raw: str | None) -> float | None:
    """Parse numbers like ``1 200 000``, ``1 200 000``, ``4.000.000``, ``12,5``.

    Returns ``None`` for ambiguous enumerations such as ``10, 30, 60``.
    Callers may use :func:`last_number_in_token` to get the value actually
    attached to the unit.
    """
    if not raw:
        return None
    text = clean_text(raw)

    # Enumerations of doses are not a single concentration.
    if re.search(r"\d+\s*,\s*\d+\s*,\s*\d+", text):
        return None

    # Russian / European thousand separators: 1 200 000, 1.200.000, 4.000.000
    if re.fullmatch(r"\d{1,3}(?:[ .]\d{3})+", text):
        return float(re.sub(r"[ .]", "", text))
    # Single group with a dot is thousands in this dataset (e.g. 2.500 ME).
    if re.fullmatch(r"\d\.\d{3}", text):
        return float(text.replace(".", ""))

    candidate = text.replace(" ", "").replace(",", ".")
    try:
        return float(candidate)
    except ValueError:
        return None


def last_number_in_token(raw: str) -> float | None:
    """Fallback for enumerations: ``10, 30, 60`` -> ``60``."""
    numbers = re.findall(r"\d+", clean_text(raw))
    if not numbers:
        return None
    return float(numbers[-1])


_DOSE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bмкг\s*/\s*кг\b|\bmcg\s*/\s*kg\b", "mcg"),
    (r"\b(?:ме|iu|ед|единиц)\s*/\s*кг\b|\biu\s*/\s*kg\b", "iu"),
    (r"\bмг\s*/\s*кг\b|\bmg\s*/\s*kg\b", "mg"),
    (r"\bмл\s*/\s*(?:кг|животное)\b", "ml"),
    (r"\bшт\b|\bтаблетк\w*\b|\bкапсул\w*\b", "count"),
)

_CONC_PATTERNS: tuple[tuple[str, str, str], ...] = (
    (
        r"\bме\s*/\s*г\b|\biu\s*/\s*g\b|\bed\s*/\s*г\b"
        r"|\bв\s+1\s+г\b|\bна\s+1\s+г\b",
        "iu_per_g",
        "г",
    ),
    (r"\bмкг\s*/\s*мл\b", "mcg_per_ml", "мл"),
    (r"\bмг\s*/\s*таб\b|\bмг\s+в\s+таблетке\b", "mg_per_tab", "шт"),
    (r"\bмг\s*/\s*мл\b|\bmg\s*/\s*ml\b", "mg_per_ml", "мл"),
    (
        r"\bме\s*/\s*мл\b|\bme\s*/\s*мл\b|\biu\s*/\s*ml\b|\bed\s*/\s*мл\b"
        r"|\bме\s+в\s+1\s+мл\b|\bme\s+в\s+1\s+мл\b",
        "iu_per_ml",
        "мл",
    ),
    (r"\b(?:ме|me|iu|ed|ед|единиц)\b", "iu_per_ml", "мл"),
    (r"%", "percent", "мл"),
)

_IU_WORDS = ("ме", "me", "iu", "ed", "ед", "единиц", "международн")


def detect_dose_kind(*texts: str | None) -> str:
    """Detect dose kind from dose unit / notes fields (never from composition)."""
    text = clean_text(" ".join(t or "" for t in texts)).lower()
    for pattern, kind in _DOSE_PATTERNS:
        if re.search(pattern, text, flags=re.I):
            return kind
    # Bare IU marker in notes: "Доза в МЕ! 30-50 МЕ", "0.5 ЕД/кг".
    if any(re.search(rf"\b{re.escape(word)}\b", text) for word in _IU_WORDS):
        return "iu"
    if "fixed" in text:
        return "fixed"
    return "unknown"


def detect_concentration_unit(text: str | None) -> tuple[str, str]:
    """Return ``(kind, admin_unit)`` for a composition fragment."""
    normalized = clean_text(text).lower()
    for pattern, kind, admin in _CONC_PATTERNS:
        if re.search(pattern, normalized, flags=re.I):
            return kind, admin
    return "unknown", "мл"


def detect_dose_basis(unit: str | None) -> str:
    """per_kg | per_animal | per_feed from the typed dose unit field.

    Mirrors the app dispatch: «мг/кг корма» (ppm) has no volume at all,
    «…/животное» doses are not multiplied by weight.
    """
    lowered = clean_text(unit).lower()
    if "корма" in lowered:
        return "per_feed"
    if "животное" in lowered or "голову" in lowered or "особь" in lowered:
        return "per_animal"
    return "per_kg"


_BASIS_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bме\s*/\s*г\b|\biu\s*/\s*g\b|\bед\s*/\s*г\b|\bв\s+1\s+г\b|\bна\s+1\s+г\b|/\s*г\b", "г"),
    (
        r"\b(?:мг|мкг|ме|me|iu|ед)\s*/\s*(?:мл|ml|см3|см³)\b"
        r"|\bв\s+1\s+(?:мл|см3|см³)\b|\bна\s+1\s+(?:мл|см3|см³)\b"
        r"|/\s*(?:мл|см3|см³)\b",
        "мл",
    ),
    (r"/\s*(?:таб|шт)\b|\bв\s+(?:таблетке|капсуле)\b", "шт"),
)


def detect_concentration_basis(text: str | None) -> str | None:
    """Explicit volume/mass basis only; ``None`` when the text has none.

    A registry composition like «имидаклоприд - 94,60 мг» (a spot-on collar)
    or «ДВ — колистина сульфат 6 000 000 МЕ» (a premix) states amounts
    without any «в 1 мл / в 1 г» basis. Defaulting such numbers to mg/ml
    fabricates a concentration — refuse instead (fail closed).
    """
    normalized = clean_text(text).lower()
    for pattern, basis in _BASIS_PATTERNS:
        if re.search(pattern, normalized, flags=re.I):
            return basis
    return None


INN_ALIASES: dict[str, tuple[str, ...]] = {
    "йод": ("йод", "йодид"),
    "ихтаммол": ("ихтиол",),
    "ретинол": ("ретинол", "витамин а"),
    "токоферол": ("токоферол", "витамин е"),
    "альфа-токоферола ацетат": ("токоферол", "витамин е"),
    "повидон-йод": ("йодоповидон", "повидон"),
}

# Vitamin D is spelled four ways across the datasets: холекальциферол,
# колекальциферол, the Элеовит typo «колекалициферол» and plain «витамин Д3».
_VIT_D_ALIASES = (
    "холекальциферол",
    "колекальциферол",
    "колекалициферол",
    "кальциферол",
    "витамин д3",
    "витамин д",
)
for _vit_d in ("холекальциферол", "колекальциферол", "колекалициферол", "кальциферол"):
    INN_ALIASES.setdefault(_vit_d, _VIT_D_ALIASES)

# Species names in drugs_calc.json are Russian; dosage_database.json keys are
# English. The same mapping the VetVoice app uses (AnimalDosage.getForAnimal).
_SPECIES_TO_KEYS: tuple[tuple[str, str], ...] = (
    ("собак", "dogs"),
    ("dog", "dogs"),
    ("кошк", "cats"),
    ("cat", "cats"),
    ("крс", "cattle"),
    ("cattle", "cattle"),
    ("коро", "cattle"),
    ("мрс", "sheep"),
    ("овц", "sheep"),
    ("коз", "sheep"),
    ("sheep", "sheep"),
    ("свин", "pigs"),
    ("pig", "pigs"),
    ("лошад", "horses"),
    ("horse", "horses"),
    ("птиц", "poultry"),
    ("poultry", "poultry"),
    ("куриц", "poultry"),
    ("кролик", "rabbits"),
    ("rabbit", "rabbits"),
    ("норк", "minks"),
    ("mink", "minks"),
    ("пушн", "minks"),
    ("рыб", "fish"),
    ("fish", "fish"),
)


def species_keys(ru_name: str) -> list[str]:
    """Russian species name -> dosage_database keys (several may fit)."""
    lowered = clean_text(ru_name).lower().replace("ё", "е")
    keys: list[str] = []
    for needle, key in _SPECIES_TO_KEYS:
        if needle in lowered and key not in keys:
            keys.append(key)
    return keys

_PLACEHOLDER_INNS = {
    "отсутствует",
    "не присвоено",
    "не указано",
    " нет ",
    "#####",
    "препарата растительного происхождения",
    "препарат растительного происхождения",
    "средство растительного происхождения",
}


def is_placeholder_inn(value: str | None) -> bool:
    text = clean_text(value).lower().strip(" .!?")
    if not text:
        return True
    if text in _PLACEHOLDER_INNS:
        return True
    if text == "#####" or re.fullmatch(r"[#\-]+", text):
        return True
    return False


def is_iu_word(word: str) -> bool:
    lowered = clean_text(word).lower()
    return any(lowered.startswith(prefix) for prefix in _IU_WORDS)
