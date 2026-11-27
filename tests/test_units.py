from vetvoice_canon.units import (
    clean_text,
    detect_concentration_unit,
    detect_dose_kind,
    parse_loose_number,
)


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
