# Настройка Notion для Bion sync

## 1. Создать Notion integration

1. Откройте Notion Developer portal.
2. Создайте internal integration для workspace Bion.
3. Выдайте capabilities на чтение, создание и обновление страниц.
4. Скопируйте integration token.
5. Сохраните token только в локальной env-переменной или GitHub Secret `NOTION_TOKEN`.

Токены, реальные page IDs/database IDs, `.env` и `sync_state*.json` не коммитятся.

## 2. Расшарить root page

Создайте root page, например `Bion Knowledge Base`. В меню страницы выберите `Add connections` и добавьте integration. Без этого Notion API обычно вернёт `403` или `404`.

## 3. Получить parent page id

Откройте root page в браузере и скопируйте ID из URL. Скрипты принимают ID с дефисами и без дефисов.

Локально:

```bash
export NOTION_PARENT_PAGE_ID="REPLACE_WITH_PARENT_PAGE_ID"
```

В GitHub Actions добавьте secret `NOTION_PARENT_PAGE_ID`.

## 4. Создать базы

Создайте базы вручную:

- Source Registry;
- Clinical Facts;
- Decision Rules.

Минимальный набор relation properties:

- `Clinical Facts.Sources` -> `Source Registry`;
- `Decision Rules.Clinical facts` -> `Clinical Facts`;
- `Decision Rules.Sources` -> `Source Registry`.

Если позже добавляются Calculators, Warnings или QA Test Cases, сначала обновите CSV, `notion_database_config.yaml`, документацию и validation.

## 5. Прописать database ids

В production не коммитьте реальные IDs. Используйте env/Secrets:

```bash
export NOTION_DB_SOURCE_REGISTRY_ID="REPLACE_WITH_SOURCE_REGISTRY_DATABASE_ID"
export NOTION_DB_CLINICAL_FACTS_ID="REPLACE_WITH_CLINICAL_FACTS_DATABASE_ID"
export NOTION_DB_DECISION_RULES_ID="REPLACE_WITH_DECISION_RULES_DATABASE_ID"
```

`notion_database_config.yaml` содержит placeholders `${NOTION_DB_*}`. Скрипты подставляют env-переменные во время запуска.

## 6. Проверить dry-run

```bash
python scripts/validate_bion_content.py --root . --strict
python scripts/notion_md_importer.py --source ./notion_content/pages --parent-page-id dry_run_page --dry-run
python scripts/notion_csv_to_database.py --source ./notion_content/databases --config ./notion_database_config.example.yaml --dry-run
```

Реальный sync запускайте только после успешного dry-run и ручной проверки схем в Notion.
