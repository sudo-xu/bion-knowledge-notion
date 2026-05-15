#!/usr/bin/env python3
"""Validate Bion knowledge-base content before Notion sync."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml

TEXT_SUFFIXES = {".csv", ".env", ".json", ".md", ".py", ".txt", ".yaml", ".yml"}
SKIP_DIRS = {".git", ".mypy_cache", ".pytest_cache", "__pycache__"}

CLINICAL_FILENAMES = {
    "clinical_facts.csv": "clinical_fact",
    "decision_rules.csv": "decision_rule",
    "calculators.csv": "calculator",
    "warnings.csv": "warning",
}

SOURCE_REGISTRY_FILENAME = "source_registry.csv"

FIELD_ALIASES = {
    "source_id": ("source_id", "source ids", "source id", "source_ids", "source ids", "источник", "источники"),
    "source_url": ("source_url", "source url", "url", "link", "source link"),
    "status": ("status", "review status", "статус"),
    "owner": ("owner", "владелец"),
    "reviewer": ("reviewer", "scientific reviewer", "clinical reviewer", "reviewed by", "рецензент"),
    "last_verified_at": (
        "last_verified_at",
        "last verified at",
        "last reviewed",
        "last checked",
        "verified at",
        "reviewed at",
        "дата проверки",
    ),
    "evidence_level": ("evidence_level", "evidence level", "level of evidence", "уровень доказательности"),
    "fallback": ("fallback", "fallback outcome", "fallback_outcome", "insufficient data fallback"),
}

REQUIRED_CLINICAL_FIELDS = (
    "source_id",
    "status",
    "owner",
    "reviewer",
    "last_verified_at",
    "evidence_level",
)

REQUIRED_SOURCE_FIELDS = ("source_id", "source_url", "status", "owner", "reviewer", "last_verified_at")

SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bntn_[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bsecret_[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{30,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(
        r"(?i)\b(?:token|secret|api[_-]?key|password)\b\s*[:=]\s*['\"]?([A-Za-z0-9_./+=:-]{24,})['\"]?"
    ),
)

REAL_NOTION_ID_RE = re.compile(r"\b(?:[0-9a-fA-F]{32}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\b")


@dataclass
class Finding:
    level: str
    path: Path
    message: str
    line: int | None = None

    def render(self, root: Path) -> str:
        try:
            rel = self.path.relative_to(root)
        except ValueError:
            rel = self.path
        suffix = f":{self.line}" if self.line else ""
        return f"{rel}{suffix}: {self.message}"


def canonical_name(value: str) -> str:
    return re.sub(r"[\s_-]+", " ", value.strip().lower())


def header_lookup(headers: Iterable[str]) -> dict[str, str]:
    return {canonical_name(header): header for header in headers}


def find_header(headers: Iterable[str], canonical_field: str) -> str | None:
    lookup = header_lookup(headers)
    for alias in FIELD_ALIASES[canonical_field]:
        header = lookup.get(canonical_name(alias))
        if header:
            return header
    return None


def value_for(row: dict[str, str], headers: Iterable[str], canonical_field: str) -> str:
    header = find_header(headers, canonical_field)
    if not header:
        return ""
    return (row.get(header) or "").strip()


def split_ids(value: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,;|]", value or "") if part.strip()]


def is_placeholder(value: str) -> bool:
    normalized = value.strip().lower()
    if not normalized:
        return True
    placeholder_markers = (
        "${",
        "changeme",
        "dry_run",
        "example",
        "needs_",
        "placeholder",
        "replace",
        "secret_xxx",
        "test_",
        "todo",
        "xxx",
        "xxxxxxxx",
    )
    return any(marker in normalized for marker in placeholder_markers)


def iter_text_files(root: Path) -> Iterable[Path]:
    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            yield path


def read_text_safely(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="ignore")


def load_source_registry(root: Path) -> dict[str, str]:
    registry: dict[str, str] = {}
    for path in root.rglob(SOURCE_REGISTRY_FILENAME):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            headers = reader.fieldnames or []
            for row in reader:
                source_id = value_for(row, headers, "source_id")
                source_url = value_for(row, headers, "source_url")
                if source_id:
                    registry[source_id] = source_url
    return registry


def validate_csv(path: Path, root: Path, source_registry: dict[str, str], strict: bool) -> list[Finding]:
    findings: list[Finding] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []
        if not headers:
            findings.append(Finding("error", path, "CSV пустой или без заголовков"))
            return findings

        filename = path.name
        content_type = CLINICAL_FILENAMES.get(filename)
        required_fields = REQUIRED_SOURCE_FIELDS if filename == SOURCE_REGISTRY_FILENAME else REQUIRED_CLINICAL_FIELDS

        if filename == SOURCE_REGISTRY_FILENAME or content_type:
            for field in required_fields:
                if not find_header(headers, field):
                    findings.append(Finding("error", path, f"нет обязательной колонки для поля {field}"))

        if content_type == "decision_rule" and not find_header(headers, "fallback"):
            findings.append(Finding("error", path, "decision rule CSV должен иметь колонку fallback outcome"))

        for row_number, row in enumerate(reader, start=2):
            line_path = Path(f"{path}")
            if filename == SOURCE_REGISTRY_FILENAME:
                for field in required_fields:
                    value = value_for(row, headers, field)
                    if not value:
                        findings.append(Finding("error", line_path, f"пустое обязательное поле {field}", row_number))
                continue

            if not content_type:
                continue

            for field in required_fields:
                value = value_for(row, headers, field)
                if not value:
                    findings.append(Finding("error", line_path, f"пустое обязательное поле {field}", row_number))

            source_ids = split_ids(value_for(row, headers, "source_id"))
            if not source_ids:
                findings.append(Finding("error", line_path, "клинический объект без source_id", row_number))
            for source_id in source_ids:
                if source_id not in source_registry:
                    findings.append(
                        Finding("error", line_path, f"source_id {source_id} отсутствует в source_registry.csv", row_number)
                    )
                elif not source_registry[source_id]:
                    findings.append(
                        Finding("error", line_path, f"source_id {source_id} не имеет URL в source_registry.csv", row_number)
                    )

            status = value_for(row, headers, "status").lower()
            reviewer = value_for(row, headers, "reviewer")
            if status == "approved" and (not reviewer or reviewer == "NEEDS_REVIEWER"):
                findings.append(Finding("error", line_path, "Approved объект должен иметь reviewer", row_number))

            evidence_level = value_for(row, headers, "evidence_level")
            if not evidence_level:
                findings.append(
                    Finding("error", line_path, "нет evidence level или NEEDS_EVIDENCE_GRADING", row_number)
                )

            if content_type == "decision_rule":
                fallback = value_for(row, headers, "fallback")
                if "insufficient_data" not in fallback:
                    findings.append(
                        Finding("error", line_path, "decision rule должен иметь fallback outcome insufficient_data", row_number)
                    )

            if strict and content_type in {"calculator", "warning"} and status == "approved":
                findings.append(
                    Finding(
                        "warning",
                        line_path,
                        "Approved calculator/warning требует отдельной ручной проверки в PR",
                        row_number,
                    )
                )

    return findings


def parse_front_matter(text: str) -> dict[str, Any]:
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    if end == -1:
        return {}
    try:
        parsed = yaml.safe_load(text[4:end]) or {}
    except yaml.YAMLError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def normalized_metadata(metadata: dict[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for key, value in metadata.items():
        result[canonical_name(str(key))] = "" if value is None else str(value).strip()
    return result


def metadata_value(metadata: dict[str, str], canonical_field: str) -> str:
    for alias in FIELD_ALIASES[canonical_field]:
        value = metadata.get(canonical_name(alias))
        if value:
            return value
    return ""


def validate_structured_metadata(path: Path, metadata: dict[str, Any]) -> list[Finding]:
    findings: list[Finding] = []
    normalized = normalized_metadata(metadata)
    content_type = normalized.get("content type") or normalized.get("content_type") or normalized.get("type") or ""
    content_type = content_type.strip().lower()
    if content_type not in {"clinical_fact", "clinical fact", "decision_rule", "decision rule", "calculator", "warning"}:
        return findings

    for field in REQUIRED_CLINICAL_FIELDS:
        if not metadata_value(normalized, field):
            findings.append(Finding("error", path, f"structured clinical metadata: нет поля {field}"))

    if content_type in {"decision_rule", "decision rule"}:
        fallback = metadata_value(normalized, "fallback")
        if "insufficient_data" not in fallback:
            findings.append(Finding("error", path, "decision rule без fallback outcome insufficient_data"))

    status = metadata_value(normalized, "status").lower()
    reviewer = metadata_value(normalized, "reviewer")
    if status == "approved" and (not reviewer or reviewer == "NEEDS_REVIEWER"):
        findings.append(Finding("error", path, "Approved объект должен иметь reviewer"))

    return findings


def validate_markdown(path: Path) -> list[Finding]:
    text = read_text_safely(path)
    findings: list[Finding] = []
    stripped = text.lstrip()
    if not stripped.startswith("# ") and not stripped.startswith("---\n"):
        findings.append(Finding("warning", path, "Markdown желательно начинать с H1 или YAML front matter"))
    findings.extend(validate_structured_metadata(path, parse_front_matter(text)))
    if "Approved" in text and "source_id" not in text.lower() and "source id" not in text.lower():
        findings.append(Finding("warning", path, "упоминается Approved без явного source_id контекста"))
    return findings


def walk_yaml_objects(value: Any) -> Iterable[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_yaml_objects(child)
    elif isinstance(value, list):
        for item in value:
            yield from walk_yaml_objects(item)


def validate_yaml_file(path: Path) -> list[Finding]:
    try:
        parsed = yaml.safe_load(read_text_safely(path))
    except yaml.YAMLError as exc:
        return [Finding("error", path, f"YAML не парсится: {exc}")]
    findings: list[Finding] = []
    for item in walk_yaml_objects(parsed):
        findings.extend(validate_structured_metadata(path, item))
    return findings


def validate_secrets(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for path in iter_text_files(root):
        text = read_text_safely(path)
        for line_number, line in enumerate(text.splitlines(), start=1):
            for pattern in SECRET_PATTERNS:
                match = pattern.search(line)
                if not match:
                    continue
                candidate = match.group(1) if match.groups() else match.group(0)
                if not is_placeholder(candidate):
                    findings.append(Finding("error", path, "найдена строка, похожая на реальный секрет или токен", line_number))
                    break
            if path.name.startswith("sync_state") and REAL_NOTION_ID_RE.search(line) and not is_placeholder(line):
                findings.append(Finding("error", path, "sync_state содержит реальный Notion ID; не храните его в репозитории", line_number))
    return findings


def validate_content(root: Path, strict: bool = False) -> list[Finding]:
    findings: list[Finding] = []
    source_registry = load_source_registry(root)

    for path in iter_text_files(root):
        suffix = path.suffix.lower()
        if suffix == ".csv":
            findings.extend(validate_csv(path, root, source_registry, strict))
        elif suffix == ".md":
            findings.extend(validate_markdown(path))
        elif suffix in {".yaml", ".yml"}:
            findings.extend(validate_yaml_file(path))

    findings.extend(validate_secrets(root))
    return findings


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Bion content before Notion sync")
    parser.add_argument("--root", default=".", help="Repository root")
    parser.add_argument("--strict", action="store_true", help="Treat clinical metadata checks as release-blocking")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    findings = validate_content(root, strict=args.strict)
    errors = [finding for finding in findings if finding.level == "error"]
    warnings = [finding for finding in findings if finding.level == "warning"]

    print("Отчёт проверки Bion content")
    print(f"Корень: {root}")
    print(f"Строгий режим: {'да' if args.strict else 'нет'}")

    if errors:
        print("\nОшибки:")
        for finding in errors:
            print(f"- {finding.render(root)}")

    if warnings:
        print("\nПредупреждения:")
        for finding in warnings:
            print(f"- {finding.render(root)}")

    if errors:
        print("\nИтог: проверка не пройдена.")
        sys.exit(1)

    print("\nИтог: проверка пройдена.")


if __name__ == "__main__":
    main()
