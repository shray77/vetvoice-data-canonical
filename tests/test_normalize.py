from pathlib import Path

from vetvoice_canon.cli import main
from vetvoice_canon.gates import run_gates
from vetvoice_canon.normalize import dumps_canonical, generate_document

FIXTURES = Path(__file__).parent / "fixtures"
DIRTY = FIXTURES / "sources"
CLEAN = FIXTURES / "clean"


def _document(source_dir):
    return generate_document(source_dir)


def _by_id(document, drug_id):
    return next(record for record in document["records"] if record["id"] == drug_id)


def test_source_hash_ignores_windows_line_endings():
    from vetvoice_canon.normalize import _source_hash

    assert _source_hash(b'{"a": 1}\n') == _source_hash(b'{"a": 1}\r\n')


def test_dirty_fixture_is_normalized_deterministically():
    first = _document(DIRTY)
    second = _document(DIRTY)
    assert dumps_canonical(first) == dumps_canonical(second)
    assert len(first["records"]) == 24
    assert first["source_sha256"]["drugs_calc.json"]


def test_b4_conflict_is_flagged_not_silently_trusted():
    document = _document(DIRTY)
    record = _by_id(document, 768)
    # МЕ-доза + МЕ-лейбл: перенос B-4 законен (units согласованы), но число
    # даёт невозможный объём — конфликт виден в самой записи.
    assert record["concentration_kind"] == "iu_per_ml"
    assert "b4_unit_transfer" in record["issues"]
    assert record["volume_10kg"] == 10000
    assert record["status"] == "conflict"
    assert "implausible_volume" in record["issues"]


def test_b4_poisoning_case_is_flagged_not_silently_trusted():
    # мг-доза при МЕ-лейбле концентрации: перенос отравил бы расчёт —
    # конфликт без числа (Димоксан-класс, 17 реальных записей).
    document = _document(DIRTY)
    record = _by_id(document, 1507)
    assert record["concentration_kind"] == "conflict"
    assert "concentration_unit_iu_but_kind_mg" in record["issues"]
    assert record["volume_10kg"] is None


def test_percent_concentration_is_not_divided_as_mg_per_ml():
    # АвиБлю-класс: «17.8 %» — не мг/мл, деление дало бы ×10 передоз.
    record = _by_id(_document(DIRTY), 1508)
    assert record["concentration_kind"] == "percent"
    assert record["volume_10kg"] is None


def test_iu_dose_without_iu_concentration_does_not_get_mg_fallback():
    document = _document(DIRTY)
    record = _by_id(document, 409)
    assert record["dose_kind"] == "iu"
    assert record["concentration_kind"] == "mg_per_ml"
    assert record["volume_10kg"] is None
    assert record["status"] == "unknown"


def test_missing_calc_concentration_is_enriched_from_registry():
    document = _document(DIRTY)
    assert _by_id(document, 43)["concentration_value"] == 1_200_000
    assert _by_id(document, 249)["concentration_value"] == 30_000


def test_string_concentration_me_is_parsed_not_dropped():
    document = _document(DIRTY)
    assert _by_id(document, 999960)["concentration_value"] == 1000


def test_gates_report_error_for_dirty_and_pass_for_clean():
    from vetvoice_canon.model import CanonicalDrug

    dirty = [CanonicalDrug(**record) for record in _document(DIRTY)["records"]]
    clean = [CanonicalDrug(**record) for record in _document(CLEAN)["records"]]
    dirty_issues = run_gates(dirty)
    clean_issues = run_gates(clean)
    assert any(i.severity == "ERROR" and i.drug_id == 768 for i in dirty_issues)
    assert not [i for i in clean_issues if i.severity == "ERROR"]


def test_cli_check_roundtrip(tmp_path, capsys):
    canonical = tmp_path / "drugs_canonical.json"
    assert main(["normalize", "--source-dir", str(CLEAN), "--out-dir", str(tmp_path)]) == 0
    assert canonical.is_file()
    assert main(["check", "--source-dir", str(CLEAN), "--canonical", str(canonical)]) == 0
    assert "check OK" in capsys.readouterr().out
    assert main(["validate", "--canonical", str(canonical)]) == 0

    canonical.write_text(dumps_canonical({"schema_version": 999}), encoding="utf-8")
    assert main(["check", "--source-dir", str(CLEAN), "--canonical", str(canonical)]) == 1


def test_combined_inn_matches_registry_by_token_overlap():
    document = _document(DIRTY)
    record = _by_id(document, 500)
    assert record["concentration_value"] == 100
    assert record["concentration_source"] == "registry"


def test_single_concentration_fallback_is_used_for_unknown_inn():
    document = _document(DIRTY)
    record = _by_id(document, 777)
    assert record["concentration_value"] == 100
    assert record["concentration_source"] == "registry-single"


def test_withdrawal_is_enriched_from_advanced_asset():
    document = _document(DIRTY)
    record = _by_id(document, 43)
    assert record["withdrawal"]["products"]["Птица"]["eggs"] == "НЕ ПРИМЕНЯТЬ несушкам!"
    assert "лактац" in record["withdrawal"]["notes"].lower()


def test_report_command_outputs_summary(tmp_path, capsys):
    canonical = tmp_path / "drugs_canonical.json"
    main(["normalize", "--source-dir", str(DIRTY), "--out-dir", str(tmp_path)])
    assert main(["report", "--canonical", str(canonical)]) == 0
    text = capsys.readouterr().out
    assert "VetVoice canonical data report" in text
    assert "Conflict records" in text
    assert "Unresolved INNs" in text
    assert "Species doses" in text
    assert "- #768" in text


def test_dosage_database_enriches_missing_dose():
    # Skeleton's walker yielded «dosages» as the INN — the enricher was dead
    # code. Now эритропоэтин fills a record without its own dose.
    document = _document(DIRTY)
    record = _by_id(document, 990)
    assert record["dose_kind"] == "iu"
    assert record["dose_value"] == 100
    assert record["concentration_kind"] == "iu_per_ml"
    assert record["volume_10kg"] == 0.5
    assert record["status"] == "ok"
    species = {d["species"]: d for d in record["species_doses"]}
    assert species["Собаки"]["dose_kind"] == "iu"
    assert species["Кошки"]["dose_value"] == 100


def test_species_iu_conflict_is_not_collapsed_into_one_number():
    # Окситоцин: dogs 30 vs cats 5, both «Доза в МЕ!» — species keep their
    # own values, the top level stays silent.
    document = _document(DIRTY)
    record = _by_id(document, 323)
    assert record["dose_kind"] == "iu"
    assert record["dose_value"] is None
    assert record["volume_10kg"] is None
    assert "dose_conflicts_across_species" in record["issues"]
    assert "dose_unit_from_notes" in record["issues"]
    species = {d["species"]: d for d in record["species_doses"]}
    assert species["Собаки"]["dose_value"] == 30
    assert species["Кошки"]["dose_value"] == 5


def test_mislabeled_own_mg_dose_gets_iu_kind_from_notes():
    # Own «30 мг/кг» + substance note «Доза в МЕ!» — kind fixed to iu,
    # the product number kept.
    document = _document(DIRTY)
    record = _by_id(document, 991)
    assert record["dose_kind"] == "iu"
    assert record["dose_value"] == 30
    assert "dose_unit_from_notes" in record["issues"]
    assert record["volume_10kg"] == 30
    assert record["status"] == "ok"


def test_placeholder_inn_reports_no_inn_without_mining_noise():
    document = _document(DIRTY)
    record = _by_id(document, 992)
    assert record["issues"] == ["no_inn"]
    assert record["concentration_kind"] == "unknown"


def test_fixed_dose_skips_registry_mining():
    # 1281 skeleton records flooded the report with inn_not_found while
    # mining compositions their fixed dose can never use.
    document = _document(DIRTY)
    record = _by_id(document, 993)
    assert record["issues"] == []
    assert record["concentration_kind"] == "unknown"


def test_implausible_volume_marks_record_conflict_inline():
    document = _document(DIRTY)
    record = _by_id(document, 994)
    assert record["volume_10kg"] == 20000
    assert record["status"] == "conflict"
    assert "implausible_volume" in record["issues"]


def test_extract_for_any_inn_prefers_located_inn_failure():
    from vetvoice_canon.normalize import _extract_for_any_inn

    # «амоксициллин» IS found in the composition with an mg number nearby,
    # but an IU dose is requested: the honest issue is unit_mismatch, not
    # the blind inn_not_found of the last combined-INN candidate.
    result = _extract_for_any_inn(
        "амоксициллин 100 мг/мл", "амоксициллин, преднизолон", "iu"
    )
    assert result.value is None
    assert "unit_mismatch" in result.issues


def test_generation_is_stable_across_hash_seeds():
    import os
    import subprocess
    import sys

    # PYTHONHASHSEED changes set iteration order; token loops must not
    # depend on it, or the committed canonical flakes in `check` across
    # CI machines (АЙСИДИВИТ resolved to a different substance per run).
    script = (
        "from vetvoice_canon.normalize import generate_document, dumps_canonical;"
        "import sys;"
        f"sys.stdout.write(dumps_canonical(generate_document({str(DIRTY)!r})))"
    )
    outputs = []
    for seed in ("1", "42"):
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            check=True,
            env={**os.environ, "PYTHONHASHSEED": seed},
        )
        outputs.append(result.stdout)
    assert outputs[0] == outputs[1]


def test_typed_unit_beats_notes_for_dose_kind():
    # Гельминтал С: unit «мл/кг» + примечание с «мг/кг» — приложение ветвится
    # по типизированной единице, канон теперь тоже (раньше note побеждал).
    record = _by_id(_document(DIRTY), 1500)
    assert record["dose_kind"] == "ml"
    assert record["dose_basis"] == "per_kg"
    assert record["volume_10kg"] == 1.0  # 0.1 мл/кг × 10 кг
    assert record["status"] == "ok"


def test_mcg_dose_divides_by_mg_per_ml_after_thousandths():
    # Регостенол: 0.96 мкг/кг ÷ 0.25 мг/мл (зеркало фикса VV-001 приложения)
    record = _by_id(_document(DIRTY), 1501)
    assert record["dose_kind"] == "mcg"
    assert abs(record["volume_10kg"] - 0.0384) < 1e-12


def test_per_animal_dose_never_scales_with_weight():
    record = _by_id(_document(DIRTY), 1502)
    assert record["dose_basis"] == "per_animal"
    assert record["volume_10kg"] is None
    assert record["dose_value"] == 2


def test_feed_dose_has_no_volume():
    record = _by_id(_document(DIRTY), 1503)
    assert record["dose_basis"] == "per_feed"
    assert record["volume_10kg"] is None
    assert "feed_basis_dose" in record["issues"]


def test_me_unit_with_mg_concentration_refuses_to_divide():
    # Утеротон-класс: conc 50 МЕ/мл + me 30 + мг-доза. Приложение (после
    # фикса) не делит мг на МЕ-число; канон — тем более.
    record = _by_id(_document(DIRTY), 1504)
    assert record["concentration_kind"] == "iu_per_ml"
    assert record["concentration_value"] == 30
    assert record["volume_10kg"] is None


def test_registry_join_prefers_trade_name_over_shared_inn_token():
    record = _by_id(_document(DIRTY), 1505)
    assert record["concentration_source"] == "registry"
    assert record["concentration_value"] == 30000
    assert record["concentration_kind"] == "iu_per_ml"
    assert abs(record["volume_10kg"] - 5000 / 30000 * 10) < 1e-9


def test_top_level_range_is_not_used_as_a_dose():
    # Приложение не считает топовый диапазон серединой — канон тоже
    # (species-строки умеют, топовый уровень — нет).
    record = _by_id(_document(DIRTY), 1506)
    assert record["dose_value"] is None
    assert record["volume_10kg"] is None


def test_basisless_registry_amount_is_not_a_concentration():
    # Ошейник: «имидаклоприд - 94,60 мг» — это на ошейник, а не мг/мл.
    record = _by_id(_document(DIRTY), 1600)
    assert record["concentration_kind"] == "unknown"
    assert "no_volume_basis" in record["issues"]
    assert record["volume_10kg"] is None


def test_side_effects_and_unofficial_protocols_are_enriched():
    document = _document(DIRTY)
    colistin = _by_id(document, 43)
    assert any(s["effect"] == "нефротоксичность" for s in colistin["side_effects"])
    oxytocin = _by_id(document, 323)
    assert any(p["name"] == "окситоцин" for p in oxytocin["unofficial_protocols"])
    clean = _document(CLEAN)
    amoxicillin = _by_id(clean, 1)
    assert any(s["effect"] == "аллергические реакции" for s in amoxicillin["side_effects"])
    assert any(
        p["name"] == "амоксициллин" for p in amoxicillin["unofficial_protocols"]
    )


def test_vitamin_regex_alias_matches_inflected_registry_forms():
    from vetvoice_canon.composition import extract_concentration

    # «витамина А» (инфлекция) и «витамина О3» (опечатка реестра)
    result = extract_concentration(
        "В 1 мл: витамина А - 30000 ME, витамина О3 - 400 ME",
        "ретинол, холекальциферол",
        "iu",
    )
    assert result.value == 30000
    assert result.kind == "iu_per_ml"


def test_compare_with_app_simulation_has_no_divergent_numbers(tmp_path, capsys):
    # Канон согласован с расчётом приложения (порт appsim) на фикстуре:
    # расхождение чисел — это баг одной из сторон.
    assert main(["normalize", "--source-dir", str(DIRTY), "--out-dir", str(tmp_path)]) == 0
    code = main(
        [
            "compare",
            "--calc",
            str(DIRTY / "drugs_calc.json"),
            "--canonical",
            str(tmp_path / "drugs_canonical.json"),
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "divergent: 0" in out
