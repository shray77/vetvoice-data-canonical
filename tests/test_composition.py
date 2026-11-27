from vetvoice_canon.composition import extract_concentration


def test_own_iu_compound_beats_foreign_mg():
    result = extract_concentration("ретинол 30000 ME, токоферол 20 мг", "ретинол", "iu")
    assert result.value == 30_000
    assert result.kind == "iu_per_ml"
    assert not result.issues


def test_mixed_units_near_inn_fail_closed():
    result = extract_concentration("ретинол 30000 ME, токоферол 20 мг", "токоферол", "mg")
    assert result.value is None
    assert "foreign_substance_near_inn" in result.issues


def test_foreign_iu_marker_fails_closed():
    text = "колистина сульфат — 200000 ME и спектиномицин — 50 мг"
    result = extract_concentration(text, "спектиномицин", "iu")
    assert result.value is None
    assert "foreign_substance_near_inn" in result.issues


def test_nbsp_thousands_from_real_registry_record():
    result = extract_concentration("колистина сульфат – 1\u00a0200 000 МЕ", "колистин", "iu")
    assert result.value == 1_200_000


def test_enumeration_dose_uses_attached_number():
    result = extract_concentration("трилостан 10, 30, 60 мг в капсуле", "трилостан", "mg")
    assert result.value == 60


def test_iu_per_gram_keeps_gram_as_admin_unit():
    result = extract_concentration("в 1 г витамин А (ретинол) − 10000 ME", "ретинол", "iu")
    assert result.value == 10_000
    assert result.admin_unit == "г"
