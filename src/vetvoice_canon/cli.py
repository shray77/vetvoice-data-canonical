from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .gates import format_issues, run_gates
from .model import CanonicalDrug
from .normalize import generate_document, read_canonical, write_canonical
from .report import render_report


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vetvoice-canon", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    normalize = sub.add_parser("normalize", help="generate drugs_canonical.json from raw assets")
    normalize.add_argument("--source-dir", default=os.environ.get("VETVOICE_SOURCE", ""))
    normalize.add_argument("--out-dir", default="out")
    normalize.add_argument("--limit", type=int, default=None)

    check = sub.add_parser("check", help="fail if committed canonical file is stale")
    check.add_argument("--source-dir", default=os.environ.get("VETVOICE_SOURCE", ""))
    check.add_argument("--canonical", default="assets/data/drugs_canonical.json")
    check.add_argument("--limit", type=int, default=None)

    validate = sub.add_parser("validate", help="run semantic gates on a canonical file")
    validate.add_argument("--canonical", required=True)

    explain = sub.add_parser("explain", help="print one canonical record")
    explain.add_argument("--canonical", required=True)
    explain.add_argument("--id", type=int, required=True)

    report = sub.add_parser("report", help="render a Markdown report for a canonical file")
    report.add_argument("--canonical", required=True)
    report.add_argument("--out", default=None, help="write to file instead of stdout")

    return parser


def _records_from_document(document: dict) -> list[CanonicalDrug]:
    return [CanonicalDrug(**record) for record in document.get("records", [])]


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.command == "normalize":
        document = generate_document(args.source_dir, limit=args.limit)
        path = write_canonical(document, args.out_dir)
        print(f"wrote {path} ({len(document['records'])} records)")
        return 0

    if args.command == "check":
        generated = generate_document(args.source_dir, limit=args.limit)
        committed = read_canonical(args.canonical)
        if generated == committed:
            print("check OK: canonical file is up to date")
            return 0
        print("check FAILED: canonical file is stale or semantically different", file=sys.stderr)
        if "source_sha256" in committed and committed["source_sha256"] != generated["source_sha256"]:
            print("source hashes differ", file=sys.stderr)
        return 1

    if args.command == "validate":
        document = read_canonical(args.canonical)
        issues = run_gates(_records_from_document(document))
        print(format_issues(issues))
        return 1 if any(issue.severity == "ERROR" for issue in issues) else 0

    if args.command == "explain":
        document = read_canonical(args.canonical)
        for record in document.get("records", []):
            if record.get("id") == args.id:
                print(json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True))
                return 0
        print(f"id {args.id} not found", file=sys.stderr)
        return 1

    if args.command == "report":
        text = render_report(read_canonical(args.canonical))
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
            print(f"wrote {args.out}")
        else:
            print(text)
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
