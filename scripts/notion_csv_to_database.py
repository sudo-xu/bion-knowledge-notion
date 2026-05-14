#!/usr/bin/env python3
"""Import CSV rows into pre-created Notion databases.

You create the Notion databases manually or through a separate migration. This script fills them.
Why not create every database schema automatically? Because Notion schemas, API versions, and relation
objects change often enough to make blind automation a fun little liability machine.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
import yaml

NOTION_API_BASE = "https://api.notion.com/v1"
DEFAULT_NOTION_VERSION = "2026-03-11"
MAX_TEXT = 1900


class NotionClient:
    def __init__(self, token: str, notion_version: str = DEFAULT_NOTION_VERSION, dry_run: bool = False) -> None:
        if not token and not dry_run:
            raise RuntimeError("NOTION_TOKEN is required unless --dry-run is used")
        self.token = token
        self.notion_version = notion_version
        self.dry_run = dry_run
        self.session = requests.Session()

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Notion-Version": self.notion_version,
            "Content-Type": "application/json",
        }

    def request(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{NOTION_API_BASE}{path}"
        if self.dry_run:
            print(f"[DRY-RUN] {method} {url}")
            if payload:
                print(json.dumps(payload, ensure_ascii=False)[:1200])
            return {"id": f"dry_run_{int(time.time() * 1000)}"}

        for attempt in range(8):
            response = self.session.request(method, url, headers=self._headers(), json=payload, timeout=60)
            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", "1"))
                time.sleep(max(retry_after, 1))
                continue
            if 500 <= response.status_code < 600:
                time.sleep(min(2 ** attempt, 30))
                continue
            if response.status_code >= 400:
                raise RuntimeError(f"Notion API error {response.status_code}: {response.text}")
            return response.json()
        raise RuntimeError("Notion API retry limit exceeded")

    def create_database_page(self, database_id: str, properties: Dict[str, Any]) -> str:
        payload = {
            "parent": {"database_id": normalize_notion_id(database_id)},
            "properties": properties,
        }
        result = self.request("POST", "/pages", payload)
        return result["id"]


def normalize_notion_id(value: str) -> str:
    return value.replace("-", "").strip()


def rich_text_value(text: str) -> Dict[str, Any]:
    if not text:
        return {"rich_text": []}
    return {"rich_text": [{"type": "text", "text": {"content": text[:MAX_TEXT]}}]}


def title_value(text: str) -> Dict[str, Any]:
    text = text or "Untitled"
    return {"title": [{"type": "text", "text": {"content": text[:MAX_TEXT]}}]}


def select_value(text: str) -> Dict[str, Any]:
    return {"select": {"name": text[:100]}} if text else {"select": None}


def status_value(text: str) -> Dict[str, Any]:
    return {"status": {"name": text[:100]}} if text else {"status": None}


def multi_select_value(text: str) -> Dict[str, Any]:
    if not text:
        return {"multi_select": []}
    parts = [p.strip() for p in text.replace(";", ",").split(",") if p.strip()]
    return {"multi_select": [{"name": p[:100]} for p in parts[:100]]}


def number_value(text: str) -> Dict[str, Any]:
    if text is None or str(text).strip() == "":
        return {"number": None}
    normalized = str(text).replace(",", ".").strip()
    try:
        return {"number": float(normalized)}
    except ValueError:
        return rich_text_value(str(text))


def checkbox_value(text: str) -> Dict[str, Any]:
    value = str(text).strip().lower() in {"1", "true", "yes", "да", "истина", "y"}
    return {"checkbox": value}


def url_value(text: str) -> Dict[str, Any]:
    return {"url": text.strip()[:2000]} if text and text.strip() else {"url": None}


def email_value(text: str) -> Dict[str, Any]:
    return {"email": text.strip()[:200]} if text and text.strip() else {"email": None}


def date_value(text: str) -> Dict[str, Any]:
    return {"date": {"start": text.strip()}} if text and text.strip() else {"date": None}


def build_property(value: str, prop_type: str) -> Dict[str, Any]:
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
    if prop_type == "email":
        return email_value(value)
    if prop_type == "date":
        return date_value(value)
    return rich_text_value(value)


def load_state(path: Path) -> Dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"rows": {}}


def save_state(path: Path, state: Dict[str, Any]) -> None:
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def load_config(path: Path) -> Dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def row_key(csv_name: str, title: str) -> str:
    return f"{csv_name}::{title.strip().lower()}"


def import_csvs(source: Path, config_path: Path, state_path: Path, dry_run: bool, force_duplicate: bool) -> None:
    config = load_config(config_path)
    databases = config.get("databases", {})
    state = load_state(state_path)
    rows_state: Dict[str, str] = state.setdefault("rows", {})
    client = NotionClient(os.getenv("NOTION_TOKEN", ""), os.getenv("NOTION_VERSION", DEFAULT_NOTION_VERSION), dry_run=dry_run)

    for db_name, db_cfg in databases.items():
        csv_file = source / db_cfg["csv"]
        if not csv_file.exists():
            print(f"[WARN] CSV not found for {db_name}: {csv_file}")
            continue

        database_id = db_cfg["database_id"]
        title_column = db_cfg.get("title_column", "Name")
        properties_cfg = db_cfg.get("properties", {})

        with csv_file.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                title = row.get(title_column) or row.get("Название") or row.get("Name") or "Untitled"
                key = row_key(db_name, title)
                if key in rows_state and not force_duplicate:
                    print(f"[SKIP] {key} уже импортирован: {rows_state[key]}")
                    continue

                props: Dict[str, Any] = {}
                for column, prop_cfg in properties_cfg.items():
                    notion_prop = prop_cfg.get("notion", column)
                    prop_type = prop_cfg.get("type", "rich_text")
                    props[notion_prop] = build_property(row.get(column, ""), prop_type)

                print(f"[IMPORT] {db_name}: {title}")
                page_id = client.create_database_page(database_id, props)
                rows_state[key] = page_id
                save_state(state_path, state)
                time.sleep(0.36)

    print(f"Done. Imported/known rows: {len(rows_state)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Import CSV files into Notion databases")
    parser.add_argument("--source", required=True, help="Folder with CSV files")
    parser.add_argument("--config", required=True, help="YAML config with database IDs and property mappings")
    parser.add_argument("--state", default="sync_state_databases.json", help="Local sync state JSON")
    parser.add_argument("--dry-run", action="store_true", help="Print API calls without sending them")
    parser.add_argument("--force-duplicate", action="store_true", help="Create duplicate rows even if state has entries")
    args = parser.parse_args()

    source = Path(args.source)
    if not source.exists():
        print(f"Source folder not found: {source}", file=sys.stderr)
        sys.exit(1)

    import_csvs(source, Path(args.config), Path(args.state), args.dry_run, args.force_duplicate)


if __name__ == "__main__":
    main()
