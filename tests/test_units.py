from vetvoice_canon.units import (
    clean_text,
    detect_concentration_basis,
    detect_concentration_unit,
    detect_dose_basis,
    detect_dose_kind,
    parse_loose_number,
    species_keys,
)


def test_dose_basis_detection():
    assert detect_dose_basis("мг/кг") == "per_kg"
    assert detect_dose_basis("МЕ/животное") == "per_animal"
    assert detect_dose_basis("мл/голову") == "per_animal"
    assert detect_dose_basis("мг/кг корма") == "per_feed"


def test_concentration_basis_requires_explicit_marker():
    assert detect_concentration_basis("100 мг/мл") == "мл"
    assert detect_concentration_basis("в 1 г содержится 5000 МЕ") == "г"
    assert detect_concentration_basis("мг в таблетке") == "шт"
    # Базиса нет: количество «на ошейник» / «на премикс» — не концентрация
    assert detect_concentration_basis("имидаклоприд - 94,60 мг") is None
    assert detect_concentration_basis("ДВ - колистина сульфат 6 000 000 МЕ") is None


def test_nbsp_and_thousand_separators():
    assert parse_loose_number("1 200 000") == 1_200_000
    assert parse_loose_number("1\u00a0200 000") == 1_200_000
    assert parse_loose_number("4.000.000") == 4_000_000
    assert parse_loose_number("2.500") == 2_500
    assert parse_loose_number("12,5") == 12.5


def test_enumeration_is_rejected():
    assert parse_loose_number("10, 30, 60") is None
    assert clean_text("a\u00a0\u202fb") == "a b"


def test_dose_kind_from_notes_and_units():
    assert detect_dose_kind("ме/кг") == "iu"
    assert detect_dose_kind("мг/кг") == "mg"
    assert detect_dose_kind("мкг/кг") == "mcg"
    assert detect_dose_kind("", "Доза в МЕ! 30-50 МЕ") == "iu"
    assert detect_dose_kind("", "0.5 ЕД/кг") == "iu"
    assert detect_dose_kind("шт") == "count"


def test_concentration_units_include_latin_iu_and_grams():
    assert detect_concentration_unit("30000 ME") == ("iu_per_ml", "мл")
    assert detect_concentration_unit("500000 IU/ml") == ("iu_per_ml", "мл")
    assert detect_concentration_unit("10000 МЕ/г") == ("iu_per_g", "г")
    assert detect_concentration_unit("100 мг/мл") == ("mg_per_ml", "мл")
    assert detect_concentration_unit("мг/мл и 500000 МЕ/мл") == ("mg_per_ml", "мл")


def test_species_keys_map_russian_to_english():
    assert species_keys("Собаки") == ["dogs"]
    assert species_keys("Кошки") == ["cats"]
    assert species_keys("КРС") == ["cattle"]
    assert species_keys("МРС") == ["sheep"]
    assert species_keys("Свиньи") == ["pigs"]
    assert species_keys("Лошади") == ["horses"]
    assert species_keys("Птица") == ["poultry"]
    assert species_keys("Пушные звери") == ["minks"]
    assert species_keys("Пчёлы") == []


def test_vitamin_d_aliases_cover_registry_spellings():
    from vetvoice_canon.composition import _inn_variants

    # холекальциферол / колекальциферол / опечатка «колекалициферол»
    variants = _inn_variants("колекалициферол")
    assert "холекальциферол" in variants
    assert "витамин д3" in variants
    # Short INNs expand through aliases too: «йод» has no >=4 variant.
    assert "йодид" in _inn_variants("йод")
