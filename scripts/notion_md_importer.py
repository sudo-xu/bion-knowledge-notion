#!/usr/bin/env python3
"""Import a folder of Markdown files into Notion as a page tree.

This script is intentionally conservative:
- It creates pages and appends simple blocks.
- It keeps a local state file to avoid duplicate imports.
- It does not delete existing Notion content.
- It does not try to infer medical correctness. Humans still have jobs, apparently.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import requests

NOTION_API_BASE = "https://api.notion.com/v1"
DEFAULT_NOTION_VERSION = "2026-03-11"
MAX_BLOCKS_PER_APPEND = 100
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
            if not response.text:
                return {}
            return response.json()
        raise RuntimeError("Notion API retry limit exceeded")

    def create_page_under_page(self, parent_page_id: str, title: str) -> str:
        payload = {
            "parent": {"page_id": normalize_notion_id(parent_page_id)},
            "properties": {
                "title": {
                    "title": [plain_text(title[:MAX_TEXT])]
                }
            },
        }
        result = self.request("POST", "/pages", payload)
        return result["id"]

    def append_blocks(self, block_id: str, blocks: List[Dict[str, Any]]) -> None:
        block_id = normalize_notion_id(block_id)
        for chunk in chunked(blocks, MAX_BLOCKS_PER_APPEND):
            self.request("PATCH", f"/blocks/{block_id}/children", {"children": chunk})
            time.sleep(0.36)  # Notion documents an average limit near 3 requests/second.


def normalize_notion_id(value: str) -> str:
    return value.replace("-", "").strip()


def plain_text(content: str) -> Dict[str, Any]:
    return {"type": "text", "text": {"content": content[:2000]}}


def chunked(items: List[Any], n: int) -> Iterable[List[Any]]:
    for i in range(0, len(items), n):
        yield items[i : i + n]


def split_text(text: str, max_len: int = MAX_TEXT) -> List[str]:
    text = text.strip()
    if not text:
        return []
    parts: List[str] = []
    while len(text) > max_len:
        cut = text.rfind(" ", 0, max_len)
        if cut < 500:
            cut = max_len
        parts.append(text[:cut].strip())
        text = text[cut:].strip()
    if text:
        parts.append(text)
    return parts


def block(block_type: str, text: str) -> Dict[str, Any]:
    return {
        "object": "block",
        "type": block_type,
        block_type: {"rich_text": [plain_text(text)]},
    }


def paragraph_blocks(text: str) -> List[Dict[str, Any]]:
    return [block("paragraph", part) for part in split_text(text)]


def markdown_to_blocks(markdown: str) -> List[Dict[str, Any]]:
    blocks: List[Dict[str, Any]] = []
    paragraph: List[str] = []
    in_code = False
    code_lines: List[str] = []
    code_lang = "plain text"

    def flush_paragraph() -> None:
        nonlocal paragraph
        if paragraph:
            text = " ".join(line.strip() for line in paragraph).strip()
            blocks.extend(paragraph_blocks(text))
            paragraph = []

    lines = markdown.splitlines()
    for raw in lines:
        line = raw.rstrip()

        if line.startswith("```"):
            if not in_code:
                flush_paragraph()
                in_code = True
                code_lang = line.strip("`").strip() or "plain text"
                code_lines = []
            else:
                code_text = "\n".join(code_lines)
                for part in split_text(code_text, 1800):
                    blocks.append({
                        "object": "block",
                        "type": "code",
                        "code": {"rich_text": [plain_text(part)], "language": safe_code_language(code_lang)},
                    })
                in_code = False
                code_lines = []
            continue

        if in_code:
            code_lines.append(line)
            continue

        if not line.strip():
            flush_paragraph()
            continue

        # Convert markdown tables to paragraphs. True Notion table import needs a separate renderer.
        if line.startswith("|") and line.endswith("|"):
            flush_paragraph()
            compact = " | ".join(cell.strip() for cell in line.strip("|").split("|"))
            if compact.replace("-", "").replace(" ", "").replace("|", ""):
                blocks.extend(paragraph_blocks(compact))
            continue

        match = re.match(r"^(#{1,3})\s+(.+)$", line)
        if match:
            flush_paragraph()
            level = len(match.group(1))
            block_type = {1: "heading_1", 2: "heading_2", 3: "heading_3"}[level]
            blocks.append(block(block_type, match.group(2).strip()))
            continue

        if line.startswith("- ") or line.startswith("* "):
            flush_paragraph()
            blocks.append(block("bulleted_list_item", line[2:].strip()))
            continue

        if re.match(r"^\d+\.\s+", line):
            flush_paragraph()
            text = re.sub(r"^\d+\.\s+", "", line).strip()
            blocks.append(block("numbered_list_item", text))
            continue

        if line.startswith("> "):
            flush_paragraph()
            blocks.append(block("quote", line[2:].strip()))
            continue

        paragraph.append(line)

    flush_paragraph()
    return blocks


def safe_code_language(lang: str) -> str:
    allowed = {
        "bash", "shell", "python", "javascript", "typescript", "json", "yaml", "markdown", "plain text", "sql", "html", "css"
    }
    lang = lang.lower().strip()
    return lang if lang in allowed else "plain text"


def title_from_markdown(path: Path, text: str) -> str:
    for line in text.splitlines():
        m = re.match(r"^#\s+(.+)$", line.strip())
        if m:
            return m.group(1).strip()[:120]
    return path.stem.replace("_", " ").replace("-", " ")[:120]


def load_state(path: Path) -> Dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"pages": {}}


def save_state(path: Path, state: Dict[str, Any]) -> None:
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def iter_markdown_files(source: Path) -> List[Path]:
    return sorted(source.rglob("*.md"), key=lambda p: str(p).lower())


def import_pages(source: Path, parent_page_id: str, state_path: Path, dry_run: bool, force_duplicate: bool) -> None:
    client = NotionClient(
        token=os.getenv("NOTION_TOKEN", ""),
        notion_version=os.getenv("NOTION_VERSION", DEFAULT_NOTION_VERSION),
        dry_run=dry_run,
    )
    state = load_state(state_path)
    pages_state: Dict[str, str] = state.setdefault("pages", {})

    for md_path in iter_markdown_files(source):
        rel = str(md_path.relative_to(source))
        if rel in pages_state and not force_duplicate:
            print(f"[SKIP] {rel} уже импортирован: {pages_state[rel]}")
            continue

        text = md_path.read_text(encoding="utf-8")
        title = title_from_markdown(md_path, text)
        blocks = markdown_to_blocks(text)
        print(f"[IMPORT] {rel} -> {title} ({len(blocks)} blocks)")
        page_id = client.create_page_under_page(parent_page_id, title)
        if blocks:
            client.append_blocks(page_id, blocks)
        pages_state[rel] = page_id
        save_state(state_path, state)

    print(f"Done. Imported/known pages: {len(pages_state)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Markdown files into Notion as pages")
    parser.add_argument("--source", required=True, help="Folder with .md files")
    parser.add_argument("--parent-page-id", required=True, help="Notion parent page ID")
    parser.add_argument("--state", default="sync_state_pages.json", help="Local sync state JSON")
    parser.add_argument("--dry-run", action="store_true", help="Print API calls without sending them")
    parser.add_argument("--force-duplicate", action="store_true", help="Create duplicate pages even if state has entries")
    args = parser.parse_args()

    source = Path(args.source)
    if not source.exists():
        print(f"Source folder not found: {source}", file=sys.stderr)
        sys.exit(1)

    import_pages(source, args.parent_page_id, Path(args.state), args.dry_run, args.force_duplicate)


if __name__ == "__main__":
    main()
