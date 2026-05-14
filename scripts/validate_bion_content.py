#!/usr/bin/env python3
"""Simple structural validator for Bion Markdown/CSV content."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import List

REQUIRED_CSV_FIELDS = {
    "source_registry.csv": ["Name", "Source ID", "Status", "URL", "Last checked", "Owner"],
    "clinical_facts.csv": ["Fact title", "Fact ID", "Status", "Source IDs", "Last reviewed", "Reviewer"],
    "decision_rules.csv": ["Rule name", "Rule ID", "Status", "Source IDs", "Owner"],
}


def validate_csv(path: Path, required_fields: List[str]) -> List[str]:
    errors: List[str] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        for field in required_fields:
            if field not in headers:
                errors.append(f"{path}: missing column {field}")
        for idx, row in enumerate(reader, start=2):
            for field in required_fields:
                if field in headers and not (row.get(field) or "").strip():
                    errors.append(f"{path}: row {idx} has empty {field}")
    return errors


def validate_markdown(path: Path) -> List[str]:
    text = path.read_text(encoding="utf-8")
    errors: List[str] = []
    if not text.strip().startswith("# "):
        errors.append(f"{path}: first heading should be H1")
    if "Approved" in text and "source" not in text.lower() and "источник" not in text.lower():
        errors.append(f"{path}: mentions Approved without source/source_id context")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    root = Path(args.root)
    errors: List[str] = []

    for md in root.rglob("*.md"):
        if ".git" not in md.parts:
            errors.extend(validate_markdown(md))

    for filename, fields in REQUIRED_CSV_FIELDS.items():
        for csv_path in root.rglob(filename):
            errors.extend(validate_csv(csv_path, fields))

    if errors:
        print("Validation errors:")
        for e in errors:
            print(f"- {e}")
        sys.exit(1)

    print("Validation passed")


if __name__ == "__main__":
    main()
