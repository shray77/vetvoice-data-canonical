from __future__ import annotations

from collections import Counter
from typing import Any

from .gates import run_gates
from .model import CanonicalDrug


def render_report(document: dict[str, Any]) -> str:
    records = [CanonicalDrug(**record) for record in document.get("records", [])]
    issues = run_gates(records)

    by_status = Counter(drug.status for drug in records)
    by_dose = Counter(drug.dose_kind for drug in records)
    by_conc = Counter(drug.concentration_kind for drug in records)
    by_basis = Counter(drug.dose_basis for drug in records)
    by_issue = Counter(issue.code for issue in issues)

    lines = [
        "# VetVoice canonical data report",
        "",
        f"Records: **{len(records)}**",
        f"Schema version: `{document.get('schema_version')}`",
        "",
        "## Status",
        "",
        *[f"- {name}: {count}" for name, count in by_status.most_common()],
        "",
        "## Dose kinds",
        "",
        *[f"- {name}: {count}" for name, count in by_dose.most_common()],
        "",
        "## Dose basis",
        "",
        *[
            f"- {name}: {count}"
            for name, count in sorted(by_basis.items(), key=lambda kv: -kv[1])
        ],
        "",
        "## Concentration kinds",
        "",
        *[f"- {name}: {count}" for name, count in by_conc.most_common()],
        "",
        "## Species doses",
        "",
        f"- records with species doses: {sum(1 for d in records if d.species_doses)}",
        f"- species dose rows total: {sum(len(d.species_doses) for d in records)}",
        "",
        "## Enrichment",
        "",
        f"- records with side effects: {sum(1 for d in records if d.side_effects)}",
        f"- records with unofficial protocols: {sum(1 for d in records if d.unofficial_protocols)}",
        f"- records with withdrawal data: {sum(1 for d in records if d.withdrawal)}",
        "",
        "## Gate issues",
        "",
        f"- ERROR: {sum(1 for i in issues if i.severity == 'ERROR')}",
        f"- WARN: {sum(1 for i in issues if i.severity == 'WARN')}",
        "",
        *[f"- `{code}`: {count}" for code, count in by_issue.most_common()],
        "",
        "## Unresolved INNs",
        "",
    ]

    unresolved = [drug for drug in records if "inn_not_found" in drug.issues]
    unresolved_counts = Counter(drug.inn for drug in unresolved)
    lines.append(
        "(registry mining runs only for per-kg dose kinds with a real INN; "
        "placeholder INNs are reported as no_inn)"
    )
    lines.append("")
    if unresolved_counts:
        for inn, count in unresolved_counts.most_common(10):
            lines.append(f"- `{inn}`: {count}")
        first_examples = unresolved[:5]
        lines.append("")
        lines.append("Examples:")
        lines.extend(f"- #{drug.id} {drug.name} — `{drug.inn}`" for drug in first_examples)
    else:
        lines.append("- none")

    lines.extend(["", "## Conflict records", ""])

    conflicts = [drug for drug in records if drug.status == "conflict"]
    if conflicts:
        lines.extend(f"- #{drug.id} {drug.name}: {', '.join(drug.issues)}" for drug in conflicts[:60])
        if len(conflicts) > 60:
            lines.append(f"- … and {len(conflicts) - 60} more")
    else:
        lines.append("- none")

    return "\n".join(lines) + "\n"
