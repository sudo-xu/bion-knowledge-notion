#!/usr/bin/env python3
"""Apply Notion database relations after CSV import."""

from __future__ import annotations

import argparse
import csv
import os
import sys
import time
from pathlib import Path
from typing import Any

from notion_csv_to_database import DEFAULT_NOTION_VERSION, NotionClient, load_config, load_state, state_key


def split_keys(value: str) -> list[str]:
    return [part.strip() for part in (value or "").replace(";", ",").split(",") if part.strip()]


def load_rows_by_database(source: Path, config: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    rows_by_db: dict[str, list[dict[str, str]]] = {}
    for db_name, db_cfg in config.get("databases", {}).items():
        csv_path = source / db_cfg.get("csv", "")
        if not csv_path.exists():
            continue
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows_by_db[db_name] = list(csv.DictReader(handle))
    return rows_by_db


def page_id_for(state: dict[str, Any], database_name: str, unique_key: str) -> str | None:
    entry = state.get("rows", {}).get(state_key(database_name, unique_key))
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict):
        return entry.get("notion_page_id")
    return None


def relation_payload(target_page_ids: list[str]) -> dict[str, Any]:
    return {"relation": [{"id": page_id} for page_id in target_page_ids]}


def apply_relations(source: Path, config_path: Path, state_path: Path, dry_run: bool) -> int:
    config = load_config(config_path)
    state = load_state(state_path)
    relations = config.get("relations", [])
    rows_by_db = load_rows_by_database(source, config)
    client = NotionClient(os.getenv("NOTION_TOKEN", ""), os.getenv("NOTION_VERSION", DEFAULT_NOTION_VERSION), dry_run=dry_run)
    warnings = 0
    updates = 0

    for relation in relations:
        name = relation.get("name", "unnamed relation")
        from_db = relation["from_database"]
        to_db = relation["to_database"]
        from_key_column = relation["from_key_column"]
        to_key_column = relation["to_key_column"]
        source_column = relation["source_column"]
        notion_property = relation["notion_property"]

        from_rows = rows_by_db.get(from_db)
        if not from_rows:
            print(f"[WARN] {name}: source CSV for {from_db} not found or empty")
            warnings += 1
            continue

        for row_number, row in enumerate(from_rows, start=2):
            from_key = (row.get(from_key_column) or "").strip()
            if not from_key:
                print(f"[WARN] {name}: row {row_number} missing {from_key_column}")
                warnings += 1
                continue

            from_page_id = page_id_for(state, from_db, from_key)
            if not from_page_id:
                print(f"[WARN] {name}: Notion page not found in state for {from_db}::{from_key}")
                warnings += 1
                continue

            target_keys = split_keys(row.get(source_column, ""))
            if not target_keys:
                print(f"[WARN] {name}: row {row_number} has no targets in {source_column}")
                warnings += 1
                continue

            target_page_ids: list[str] = []
            for target_key in target_keys:
                target_page_id = page_id_for(state, to_db, target_key)
                if not target_page_id:
                    print(f"[WARN] {name}: relation target not found: {to_db}::{target_key}")
                    warnings += 1
                    continue
                target_page_ids.append(target_page_id)

            if not target_page_ids:
                continue

            print(f"[RELATION] {from_db}::{from_key} -> {to_db} [{', '.join(target_keys)}]")
            client.update_database_page(from_page_id, {notion_property: relation_payload(target_page_ids)})
            updates += 1
            time.sleep(0.36)

    if dry_run:
        print("[DRY-RUN] Relations were not written.")
    print(f"Готово. relation_updates={updates}, warnings={warnings}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply Notion relations after CSV import")
    parser.add_argument("--source", required=True, help="Folder with CSV files")
    parser.add_argument("--config", required=True, help="YAML config with relation mappings")
    parser.add_argument("--state", default="sync_state_databases.json", help="CSV import state JSON")
    parser.add_argument("--dry-run", action="store_true", help="Print relation updates without sending them")
    args = parser.parse_args()

    source = Path(args.source)
    if not source.exists():
        print(f"Source folder not found: {source}", file=sys.stderr)
        sys.exit(1)

    exit_code = apply_relations(source, Path(args.config), Path(args.state), args.dry_run)
    if exit_code:
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
