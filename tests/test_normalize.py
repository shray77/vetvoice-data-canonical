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


def test_dirty_fixture_is_normalized_deterministically():
    first = _document(DIRTY)
    second = _document(DIRTY)
    assert dumps_canonical(first) == dumps_canonical(second)
    assert len(first["records"]) == 8
    assert first["source_sha256"]["drugs_calc.json"]


def test_b4_conflict_is_flagged_not_silently_trusted():
    document = _document(DIRTY)
    record = _by_id(document, 768)
    assert record["concentration_kind"] == "conflict"
    assert "concentration_unit_iu_but_kind_mg" in record["issues"]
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
    assert "- #768" in text
