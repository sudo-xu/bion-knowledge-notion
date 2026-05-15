# Bion Notion Automation Toolkit RU

Репозиторий хранит русскоязычные Markdown/CSV/YAML/Python-артефакты для наполнения Notion-рабочего пространства Bion.

**GitHub is source of truth. Notion is reading/collaboration surface.**

## Схема

```text
GitHub repository
  -> validation
  -> GitHub Actions
  -> Notion API
  -> Notion workspace
```

## Быстрый путь

Установить зависимости:

```bash
python -m pip install -r requirements.txt
```

Проверить контент:

```bash
python scripts/validate_bion_content.py --root . --strict
```

Dry-run Markdown-страниц:

```bash
python scripts/notion_md_importer.py \
  --source ./notion_content/pages \
  --parent-page-id dry_run_page \
  --dry-run
```

Dry-run CSV-баз:

```bash
python scripts/notion_csv_to_database.py \
  --source ./notion_content/databases \
  --config ./notion_database_config.example.yaml \
  --dry-run
```

Тесты:

```bash
python -m pytest
```

## GitHub Actions dry-run

1. Откройте `Actions -> Sync Bion docs to Notion`.
2. Запустите `workflow_dispatch`.
3. Оставьте `dry_run=true`.
4. Включите нужные флаги: `sync_pages`, `sync_databases`, `apply_relations`.
5. Скачайте artifact `notion-sync-report` и проверьте отчёты.

## Production sync

Перед реальной записью в Notion:

1. Создайте Notion integration и расшарьте root page с integration.
2. Создайте Notion databases и relation properties вручную.
3. Добавьте GitHub Secrets:
   - `NOTION_TOKEN`;
   - `NOTION_PARENT_PAGE_ID`;
   - `NOTION_DB_SOURCE_REGISTRY_ID`;
   - `NOTION_DB_CLINICAL_FACTS_ID`;
   - `NOTION_DB_DECISION_RULES_ID`.
4. Запустите workflow с `dry_run=false`.

Реальные `.env`, `sync_state*.json`, Notion page IDs/database IDs и токены не коммитятся. В репозитории допускаются только placeholders.

## Что автоматизируется

- создание/обновление Notion pages из Markdown;
- импорт CSV-строк в заранее созданные Notion databases;
- повторный idempotent sync через state mapping;
- второй проход для relations после CSV import;
- проверка источников, review-метаданных, fallback для decision rules и secret-like строк.

## Научные ограничения

Codex и automation не переводят клинические факты, правила, калькуляторы или предупреждения в `Approved` без human review. Любой clinical/scientific объект должен иметь `source_id`, ссылку через source registry, дату проверки, статус review, owner/reviewer и evidence level или `NEEDS_EVIDENCE_GRADING`.
