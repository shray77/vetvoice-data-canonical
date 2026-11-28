"""Порт расчётной ветки приложения ВетВойс для сверки с каноном.

Зеркалит ``lib/models/calc_drug.dart`` (``CalcDrug.fromJson`` B-4-перенос +
``CalcDrug.calculateDose`` на весе 10 кг топовыми полями записи, без
animal_specific). Сравнение ``compare()`` делит расхождения на классы:

- **divergent** — обе стороны посчитали, но числа разные: баг одной из
  сторон (Гельминтал С/К: канон терял мл/кг-дозу в примечании про мг/кг);
- **app_only** — приложение посчитало, канон честно отказался (fail-closed);
- **canon_only** — канон обогатил запись (реестр/дозовая база), приложение
  по своим правилам не считает.

⚠ При изменении расчёта в ``calc_drug.dart`` — обновить порт здесь (и
наоборот: расхождение в классе divergent почти всегда означает баг).
Порт отражает ПАТОЧЕННОЕ поведение приложения, включая фикс
«concentration_unit = МЕ ⇒ массовой концентрации нет» (Утеротон® Форте:
мг-доза делилась на МЕ-число 50 при concentration_me=30).
"""

from __future__ import annotations

from typing import Any


def _num(value: Any) -> float:
    """Dart's `as num? ?? 0` semantics: non-numeric → 0."""
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return 0.0


def app_calc(record: dict[str, Any], weight: float = 10.0) -> tuple[str, float | None, str]:
    """(status, volume, reason) — расчёт приложения на ``weight`` кг.

    Возвращает ``("calculated", volume, reason)`` либо ``("unknown", None,
    reason)``. Причина — ветка расчёта, для разбора расхождений.
    """
    conc = _num(record.get("concentration"))
    me = _num(record.get("concentration_me"))
    unit = str(record.get("concentration_unit") or "мг/мл")

    # B-4: единица объявила МЕ — массовой концентрации в записи нет; число
    # переносится в concentration_me только если МЕ-поле пустое.
    if _unit_declares_me(unit):
        if me <= 0 and conc > 0:
            me = conc
        conc = 0.0
    elif "%" in unit:
        # % ≠ мг/мл: деление на проценты как на мг/мл даёт ×10 мусор
        # (АвиБлю «17.8 % тиосульфата» = 178 мг/мл, а не 17.8).
        conc = 0.0

    dose = _num(record.get("dose_per_kg"))
    dmin = _num(record.get("dose_min")) or dose
    dmax = _num(record.get("dose_max")) or dose

    eff_unit = str(record.get("dose_unit") or "мг/кг")
    unit_upper = eff_unit.upper()

    if "корма" in eff_unit:
        return "unknown", None, "feed_basis"
    if eff_unit.strip().lower() == "fixed":
        # У fixed-записей встречается остаточный dose_per_kg — он не доза.
        return "unknown", None, "fixed_unit"
    # Task 264, ревью п.8: Dart после VV-068 использует единый предикат
    # unitDeclaresMe (ме/me/iu/ед в любом регистре) — порт обязан
    # распознавать тот же набор, иначе латинские ME/ЕД-юниты разойдутся
    # между приложением и каноном.
    if _unit_declares_me(eff_unit):
        me_dose = dose or ((dmin + dmax) / 2 if dmin > 0 and dmax > 0 else 0.0)
        if me_dose <= 0:
            return "unknown", None, "me_dose_missing"
        if me <= 0:
            return "unknown", None, "me_dose_without_me_conc"
        volume = me_dose / me if "животное" in eff_unit else (me_dose * weight) / me
        return "calculated", volume, "iu"
    if "мл/животное" in eff_unit:
        return "calculated", dose, "ml_per_animal"
    if "мл/кг" in eff_unit:
        return "calculated", dose * weight, "ml_per_kg"
    if conc > 0 and dose > 0:
        dose_mg = dose / 1000 if "МКГ" in unit_upper else dose
        return "calculated", (dose_mg * weight) / conc, "mass"
    return "unknown", None, "no_concentration_or_dose"


def _unit_declares_me(unit: str) -> bool:
    """«МЕ/мл», «ME/мл», «iu/ml», «ЕД/мл» — в любом регистре и алфавите."""
    lowered = unit.lower()
    return any(word in lowered for word in ("ме", "me", "iu", "ед"))


def compare(
    calc_records: list[dict[str, Any]],
    canonical_records: list[dict[str, Any]],
    tolerance: float = 0.01,
) -> dict[str, list[dict[str, Any]]]:
    """Сверка канона с расчётом приложения (на 10 кг, топовые поля)."""
    canon_by_id = {record.get("id"): record for record in canonical_records}
    result: dict[str, list[dict[str, Any]]] = {
        "divergent": [],
        "app_only": [],
        "canon_only": [],
    }
    for rec in calc_records:
        rid = rec.get("id")
        canonical = canon_by_id.get(rid)
        if canonical is None:
            continue
        status, volume, reason = app_calc(rec)
        canon_volume = canonical.get("volume_10kg")
        if status == "calculated" and volume is not None:
            if canon_volume is None:
                result["app_only"].append(
                    {"id": rid, "name": rec.get("name", ""), "app": volume, "reason": reason}
                )
            else:
                scale = max(abs(volume), abs(canon_volume), 1e-12)
                if abs(volume - canon_volume) / scale > tolerance:
                    result["divergent"].append(
                        {
                            "id": rid,
                            "name": rec.get("name", ""),
                            "app": volume,
                            "canon": canon_volume,
                            "reason": reason,
                        }
                    )
        elif canon_volume is not None:
            result["canon_only"].append(
                {
                    "id": rid,
                    "name": rec.get("name", ""),
                    "canon": canon_volume,
                    "reason": reason,
                    "canon_source": canonical.get("concentration_source"),
                }
            )
    return result


def format_compare(report: dict[str, list[dict[str, Any]]]) -> str:
    lines = [
        f"both computed, divergent: {len(report['divergent'])}",
        f"app computed, canonical unknown: {len(report['app_only'])}",
        f"canonical computed, app unknown: {len(report['canon_only'])}",
    ]
    for row in report["divergent"]:
        lines.append(
            f"  DIVERGENT #{row['id']} {row['name']}: app={row['app']:.6g} canon={row['canon']:.6g} ({row['reason']})"
        )
    for row in report["app_only"]:
        lines.append(f"  app-only #{row['id']} {row['name']}: {row['app']:.6g} ({row['reason']})")
    for row in report["canon_only"]:
        lines.append(
            f"  canon-only #{row['id']} {row['name']}: {row['canon']:.6g} "
            f"(app: {row['reason']}; canon source: {row['canon_source']})"
        )
    return "\n".join(lines)
