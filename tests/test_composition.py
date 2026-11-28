from vetvoice_canon.composition import extract_concentration


def test_own_iu_compound_beats_foreign_mg():
    result = extract_concentration(
        "В 1 мл: ретинол 30000 ME, токоферол 20 мг", "ретинол", "iu"
    )
    assert result.value == 30_000
    assert result.kind == "iu_per_ml"
    assert not result.issues


def test_own_substance_after_comma_wins():
    result = extract_concentration(
        "В 1 мл: ретинол 30000 ME, токоферол 20 мг", "токоферол", "mg"
    )
    assert result.value == 20
    assert result.kind == "mg_per_ml"


def test_foreign_iu_marker_fails_closed():
    text = "В 1 мл: колистина сульфат — 200000 ME и спектиномицин — 50 мг"
    result = extract_concentration(text, "спектиномицин", "iu")
    assert result.value is None
    assert "foreign_substance_near_inn" in result.issues


def test_nbsp_thousands_from_real_registry_record():
    result = extract_concentration(
        "В 1 г: колистина сульфат – 1\u00a0200 000 МЕ", "колистин", "iu"
    )
    assert result.value == 1_200_000
    assert result.kind == "iu_per_g"


def test_enumeration_dose_uses_attached_number():
    result = extract_concentration("трилостан 10, 30, 60 мг в капсуле", "трилостан", "mg")
    assert result.value == 60


def test_inn_alias_maps_retinol_to_vitamin_a():
    result = extract_concentration("витамин А (30000 МЕ/см3), витамин Е 20 мг", "ретинол", "iu")
    assert result.value == 30_000


def test_single_concentration_fallback_for_unknown_inn():
    from vetvoice_canon.composition import extract_only_concentration

    result = extract_only_concentration("амоксициллин 100 мг/мл", "mg")
    assert result.value == 100
    assert result.kind == "mg_per_ml"


def test_fallback_fails_closed_when_several_numbers_compete():
    from vetvoice_canon.composition import extract_only_concentration

    result = extract_only_concentration("актив 100 мг/мл, вспомогательное 20 мг/мл", "mg")
    assert result.value is None
    assert "ambiguous_composition" in result.issues


def test_placeholder_inn_is_not_reported_as_missing_substance():
    result = extract_concentration("АСД фракция 3 содержит 1,2% кислот", "отсутствует", "mg")
    assert result.value is None
    assert result.issues == ("no_inn",)


def test_inflected_inn_form_is_matched():
    result = extract_concentration(
        "В 1 мл: амоксициллин (200 мг), клавулановую кислоту (50 мг), преднизолон 10 мг",
        "клавулановая кислота",
        "mg",
    )
    assert result.value == 50


def test_iu_per_gram_keeps_gram_as_admin_unit():
    result = extract_concentration("в 1 г витамин А (ретинол) − 10000 ME", "ретинол", "iu")
    assert result.value == 10_000
    assert result.admin_unit == "г"
