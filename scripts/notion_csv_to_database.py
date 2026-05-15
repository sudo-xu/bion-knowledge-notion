#!/usr/bin/env python3
"""Import CSV rows into pre-created Notion databases.

Relations are intentionally handled by scripts/notion_apply_relations.py after
all rows have stable page IDs in the state mapping.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import requests
import yaml

NOTION_API_BASE = "https://api.notion.com/v1"
DEFAULT_NOTION_VERSION = "2026-03-11"
MAX_TEXT = 1900
SUPPORTED_PROPERTY_TYPES = {
    "checkbox",
    "date",
    "multi_select",
    "number",
    "rich_text",
    "select",
    "status",
    "title",
    "url",
}
LOG_REDACT_KEYS = {"database_id", "id", "page_id"}


class NotionClient:
    def __init__(self, token: str, notion_version: str = DEFAULT_NOTION_VERSION, dry_run: bool = False) -> None:
        if not token and not dry_run:
            raise RuntimeError("NOTION_TOKEN is required unless --dry-run is used")
        self.token = token
        self.notion_version = notion_version
        self.dry_run = dry_run
        self.session = requests.Session()

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Notion-Version": self.notion_version,
            "Content-Type": "application/json",
        }

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{NOTION_API_BASE}{path}"
        if self.dry_run:
            print(f"[DRY-RUN] {method} {url}")
            if payload:
                print(json.dumps(redact_for_log(payload), ensure_ascii=False)[:1200])
            dry_id = hashlib.sha1(f"{method}:{path}:{json.dumps(payload, sort_keys=True, default=str)}".encode()).hexdigest()
            return {"id": f"dry_run_{dry_id[:16]}"}

        for attempt in range(8):
            response = self.session.request(method, url, headers=self._headers(), json=payload, timeout=60)
            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", "1"))
                print(f"[RETRY] Notion 429, waiting {retry_after}s")
                time.sleep(max(retry_after, 1))
                continue
            if 500 <= response.status_code < 600:
                delay = min(2**attempt, 30)
                print(f"[RETRY] Notion {response.status_code}, waiting {delay}s")
                time.sleep(delay)
                continue
            if response.status_code >= 400:
                raise RuntimeError(f"Notion API error {response.status_code}: {response.text}")
            if not response.text:
                return {}
            return response.json()
        raise RuntimeError("Notion API retry limit exceeded")

    def create_database_page(self, database_id: str, properties: dict[str, Any]) -> str:
        payload = {
            "parent": {"database_id": normalize_notion_id(database_id)},
            "properties": properties,
        }
        result = self.request("POST", "/pages", payload)
        return result["id"]

    def update_database_page(self, page_id: str, properties: dict[str, Any]) -> None:
        self.request("PATCH", f"/pages/{normalize_notion_id(page_id)}", {"properties": properties})


def normalize_notion_id(value: str) -> str:
    return value.replace("-", "").strip()


def redact_for_log(value: Any) -> Any:
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            if key in LOG_REDACT_KEYS and isinstance(item, str) and item:
                redacted[key] = "<notion_id_redacted>"
            else:
                redacted[key] = redact_for_log(item)
        return redacted
    if isinstance(value, list):
        return [redact_for_log(item) for item in value]
    return value


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def expand_env(value: Any) -> Any:
    if isinstance(value, str):
        return os.path.expandvars(value)
    if isinstance(value, list):
        return [expand_env(item) for item in value]
    if isinstance(value, dict):
        return {key: expand_env(item) for key, item in value.items()}
    return value


def is_placeholder_database_id(value: str) -> bool:
    normalized = (value or "").strip()
    if not normalized:
        return True
    return bool(
        re.search(r"REPLACE|PLACEHOLDER|\$\{|YOUR_|DRY_RUN|EXAMPLE", normalized, flags=re.IGNORECASE)
    )


def rich_text_value(text: str) -> dict[str, Any]:
    if not text:
        return {"rich_text": []}
    return {"rich_text": [{"type": "text", "text": {"content": text[:MAX_TEXT]}}]}


def title_value(text: str) -> dict[str, Any]:
    text = text or "Untitled"
    return {"title": [{"type": "text", "text": {"content": text[:MAX_TEXT]}}]}


def select_value(text: str) -> dict[str, Any]:
    return {"select": {"name": text[:100]}} if text else {"select": None}


def status_value(text: str) -> dict[str, Any]:
    return {"status": {"name": text[:100]}} if text else {"status": None}


def multi_select_value(text: str) -> dict[str, Any]:
    if not text:
        return {"multi_select": []}
    parts = [part.strip() for part in text.replace(";", ",").split(",") if part.strip()]
    return {"multi_select": [{"name": part[:100]} for part in parts[:100]]}


def number_value(text: str) -> dict[str, Any]:
    if text is None or str(text).strip() == "":
        return {"number": None}
    normalized = str(text).replace(",", ".").strip()
    try:
        return {"number": float(normalized)}
    except ValueError as exc:
        raise ValueError(f"expected number, got {text!r}") from exc


def checkbox_value(text: str) -> dict[str, Any]:
    value = str(text).strip().lower() in {"1", "true", "yes", "да", "истина", "y"}
    return {"checkbox": value}


def url_value(text: str) -> dict[str, Any]:
    return {"url": text.strip()[:2000]} if text and text.strip() else {"url": None}


def date_value(text: str) -> dict[str, Any]:
    return {"date": {"start": text.strip()}} if text and text.strip() else {"date": None}


def build_property(value: str, prop_type: str) -> dict[str, Any]:
    prop_type = prop_type.lower().strip()
    if prop_type == "title":
        return title_value(value)
    if prop_type == "rich_text":
        return rich_text_value(value)
    if prop_type == "select":
        return select_value(value)
    if prop_type == "status":
        return status_value(value)
    if prop_type == "multi_select":
        return multi_select_value(value)
    if prop_type == "number":
        return number_value(value)
    if prop_type == "checkbox":
        return checkbox_value(value)
    if prop_type == "url":
        return url_value(value)
    if prop_type == "date":
        return date_value(value)
    raise ValueError(f"Unsupported Notion property type: {prop_type}")


def load_state(path: Path) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"rows": {}}


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def load_config(path: Path) -> dict[str, Any]:
    return expand_env(yaml.safe_load(path.read_text(encoding="utf-8")) or {})


def state_key(database_name: str, unique_key: str) -> str:
    return f"{database_name}::{unique_key.strip()}"


def normalize_row_state(entry: Any) -> dict[str, Any] | None:
    if isinstance(entry, str):
        return {"notion_page_id": entry}
    if isinstance(entry, dict):
        return entry
    return None


def row_hash(row: dict[str, str]) -> str:
    normalized = {key: (value or "").strip() for key, value in sorted(row.items())}
    return hashlib.sha256(json.dumps(normalized, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def validate_database_mapping(csv_path: Path, db_name: str, db_cfg: dict[str, Any]) -> None:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = set(reader.fieldnames or [])

    title_column = db_cfg.get("title_column", "Name")
    unique_key_column = db_cfg.get("unique_key_column", title_column)
    required_columns = {title_column, unique_key_column}
    properties_cfg = db_cfg.get("properties", {})

    for column, prop_cfg in properties_cfg.items():
        prop_type = str(prop_cfg.get("type", "rich_text")).lower().strip()
        if prop_type not in SUPPORTED_PROPERTY_TYPES:
            raise ValueError(f"{db_name}: unsupported property type {prop_type!r} for column {column!r}")
        required_columns.add(column)

    missing = sorted(column for column in required_columns if column not in headers)
    if missing:
        raise ValueError(f"{db_name}: CSV {csv_path} is missing columns: {', '.join(missing)}")

    extra = sorted(headers - set(properties_cfg.keys()))
    ignored_extra = [column for column in extra if column not in {title_column, unique_key_column}]
    if ignored_extra:
        print(f"[WARN] {db_name}: CSV columns not mapped to Notion properties: {', '.join(ignored_extra)}")


def build_properties(row: dict[str, str], properties_cfg: dict[str, Any]) -> dict[str, Any]:
    props: dict[str, Any] = {}
    for column, prop_cfg in properties_cfg.items():
        notion_prop = prop_cfg.get("notion", column)
        prop_type = prop_cfg.get("type", "rich_text")
        props[notion_prop] = build_property(row.get(column, ""), prop_type)
    return props


def import_csvs(source: Path, config_path: Path, state_path: Path, dry_run: bool, update_existing: bool) -> None:
    config = load_config(config_path)
    databases = config.get("databases", {})
    state = load_state(state_path)
    rows_state: dict[str, Any] = state.setdefault("rows", {})
    client = NotionClient(os.getenv("NOTION_TOKEN", ""), os.getenv("NOTION_VERSION", DEFAULT_NOTION_VERSION), dry_run=dry_run)
    created = 0
    updated = 0
    skipped = 0

    for db_name, db_cfg in databases.items():
        csv_file = source / db_cfg["csv"]
        if not csv_file.exists():
            print(f"[WARN] CSV not found for {db_name}: {csv_file}")
            continue

        validate_database_mapping(csv_file, db_name, db_cfg)
        database_id = str(db_cfg.get("database_id", ""))
        if not dry_run and is_placeholder_database_id(database_id):
            raise RuntimeError(f"{db_name}: database_id is missing or placeholder")

        title_column = db_cfg.get("title_column", "Name")
        unique_key_column = db_cfg.get("unique_key_column", title_column)
        properties_cfg = db_cfg.get("properties", {})

        with csv_file.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for row_number, row in enumerate(reader, start=2):
                title = (row.get(title_column) or row.get("Name") or "Untitled").strip()
                unique_value = (row.get(unique_key_column) or title).strip()
                key = state_key(db_name, unique_value)
                digest = row_hash(row)
                existing = normalize_row_state(rows_state.get(key))
                props = build_properties(row, properties_cfg)

                if existing:
                    page_id = existing.get("notion_page_id")
                    if existing.get("content_hash") == digest:
                        print(f"[SKIP] {key} без изменений: {page_id}")
                        skipped += 1
                        continue
                    if not update_existing:
                        print(f"[SKIP] {key} изменился, но --update-existing не задан: {page_id}")
                        skipped += 1
                        continue
                    print(f"[UPDATE] {db_name}: {title} ({unique_value})")
                    if page_id:
                        client.update_database_page(page_id, props)
                    updated += 1
                    rows_state[key] = {
                        "database_name": db_name,
                        "unique_key": unique_value,
                        "notion_page_id": page_id,
                        "last_synced_at": utc_now(),
                        "content_hash": digest,
                    }
                    if not dry_run:
                        save_state(state_path, state)
                    continue

                print(f"[CREATE] {db_name}: {title} ({unique_value})")
                try:
                    page_id = client.create_database_page(database_id, props)
                except ValueError as exc:
                    raise ValueError(f"{db_name} row {row_number}: {exc}") from exc
                created += 1
                rows_state[key] = {
                    "database_name": db_name,
                    "unique_key": unique_value,
                    "notion_page_id": page_id,
                    "last_synced_at": utc_now(),
                    "content_hash": digest,
                }
                if not dry_run:
                    save_state(state_path, state)
                time.sleep(0.36)

    if dry_run:
        print("[DRY-RUN] State file was not written.")
    print(f"Готово. created={created}, updated={updated}, skipped={skipped}, known_rows={len(rows_state)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Import CSV files into Notion databases")
    parser.add_argument("--source", required=True, help="Folder with CSV files")
    parser.add_argument("--config", required=True, help="YAML config with database IDs and property mappings")
    parser.add_argument("--state", default="sync_state_databases.json", help="Local sync state JSON")
    parser.add_argument("--dry-run", action="store_true", help="Print API calls without sending them")
    parser.add_argument("--update-existing", action="store_true", help="Update rows already present in state")
    args = parser.parse_args()

    source = Path(args.source)
    if not source.exists():
        print(f"Source folder not found: {source}", file=sys.stderr)
        sys.exit(1)

    import_csvs(source, Path(args.config), Path(args.state), args.dry_run, args.update_existing)


if __name__ == "__main__":
    main()
