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
        "## Concentration kinds",
        "",
        *[f"- {name}: {count}" for name, count in by_conc.most_common()],
        "",
        "## Gate issues",
        "",
        f"- ERROR: {sum(1 for i in issues if i.severity == 'ERROR')}",
        f"- WARN: {sum(1 for i in issues if i.severity == 'WARN')}",
        "",
        *[f"- `{code}`: {count}" for code, count in by_issue.most_common()],
        "",
        "## Conflict records",
        "",
    ]

    conflicts = [drug for drug in records if drug.status == "conflict"]
    if conflicts:
        lines.extend(f"- #{drug.id} {drug.name}: {', '.join(drug.issues)}" for drug in conflicts[:60])
        if len(conflicts) > 60:
            lines.append(f"- … and {len(conflicts) - 60} more")
    else:
        lines.append("- none")

    return "\n".join(lines) + "\n"
