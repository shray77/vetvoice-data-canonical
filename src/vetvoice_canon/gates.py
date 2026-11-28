from __future__ import annotations

from typing import Iterable

from .model import CanonicalDrug, Issue

# Sanity ceiling for a 10 kg animal. Real injectable volumes are far below it.
MAX_ML_PER_10KG = 1000.0
MIN_ML_PER_10KG = 0.0001
# Almost no veterinary drug exceeds 100 mg/kg; higher values are usually an
# IU/mg mislabel (колистин «50000 мг/кг» is really МЕ/кг).
MAX_MG_PER_KG = 100.0


def run_gates(records: Iterable[CanonicalDrug]) -> list[Issue]:
    issues: list[Issue] = []
    for drug in records:
        raw = drug.issues

        if "concentration_unit_iu_but_kind_mg" in raw:
            issues.append(
                Issue(
                    "ERROR",
                    "iu_unit_with_mg_value",
                    drug.id,
                    "concentration_unit claims IU but the parsed value is mg — "
                    "B-4 would turn it into a false IU concentration",
                )
            )

        if drug.dose_kind == "iu" and drug.concentration_kind not in ("iu_per_ml", "iu_per_g"):
            issues.append(
                Issue(
                    "WARN",
                    "iu_dose_without_iu_concentration",
                    drug.id,
                    "IU dose has no trustworthy IU concentration; runtime must show 'по инструкции'",
                )
            )

        if drug.dose_kind == "unknown":
            issues.append(
                Issue("WARN", "unknown_dose_kind", drug.id, "dose unit could not be determined")
            )

        if drug.volume_10kg is not None:
            volume = drug.volume_10kg
            # Zero is a legitimate "no calc" result for fixed/unknown doses.
            if volume > MAX_ML_PER_10KG or (0 < volume < MIN_ML_PER_10KG):
                issues.append(
                    Issue(
                        "ERROR",
                        "implausible_volume",
                        drug.id,
                        f"computed {volume:g} {drug.admin_unit} for 10 kg — check dose/concentration units",
                    )
                )

        # Feed doses (ppm) legitimately run into hundreds of mg per kg of
        # feed — the plausibility ceiling only guards body-weight doses.
        if (
            drug.dose_kind == "mg"
            and drug.dose_basis != "per_feed"
            and drug.dose_value is not None
            and drug.dose_value > MAX_MG_PER_KG
        ):
            issues.append(
                Issue(
                    "WARN",
                    "implausible_dose",
                    drug.id,
                    f"{drug.dose_value:g} mg/kg exceeds {MAX_MG_PER_KG:g} — "
                    "check the unit (IU mislabeled as mg?)",
                )
            )

        if "feed_basis_dose" in raw:
            issues.append(
                Issue(
                    "WARN",
                    "feed_basis_dose",
                    drug.id,
                    "dose is per kg of feed (ppm): the app must show «по инструкции»",
                )
            )

        if "no_volume_basis" in raw:
            issues.append(
                Issue(
                    "WARN",
                    "concentration_without_basis",
                    drug.id,
                    "registry composition states amounts without a «в 1 мл / в 1 г» "
                    "basis — not usable as a concentration",
                )
            )

        if "b4_unit_transfer" in raw:
            issues.append(
                Issue(
                    "WARN",
                    "b4_unit_transfer",
                    drug.id,
                    "concentration value was transferred to МЕ by its unit label — "
                    "encode concentration_me explicitly in the source",
                )
            )

        if "dose_conflicts_across_species" in raw:
            issues.append(
                Issue(
                    "WARN",
                    "dose_conflicts_across_species",
                    drug.id,
                    "IU dose differs across species; only species_doses carry values",
                )
            )

        if "dose_unit_from_notes" in raw:
            issues.append(
                Issue(
                    "WARN",
                    "dose_unit_from_notes",
                    drug.id,
                    "IU dose marker came from a free-text note; encode it as a typed field",
                )
            )

        if "no_inn" in raw:
            # Placeholder INN in the source; there is nothing to be ambiguous about.
            continue

        if "foreign_substance_near_inn" in raw or "unit_mismatch" in raw:
            issues.append(
                Issue(
                    "WARN",
                    "ambiguous_composition",
                    drug.id,
                    "composition mentions several units; concentration was left unknown",
                )
            )

    return issues


def format_issues(issues: Iterable[Issue]) -> str:
    lines = [str(issue) for issue in issues]
    if not lines:
        return "OK: no issues"
    errors = sum(1 for i in issues if i.severity == "ERROR")
    warns = sum(1 for i in issues if i.severity == "WARN")
    return "\n".join(lines) + f"\nSUMMARY: {errors} errors, {warns} warnings"
