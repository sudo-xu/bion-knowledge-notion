# GitHub Actions для Notion sync

## Secrets

Обязательные:

- `NOTION_TOKEN`;
- `NOTION_PARENT_PAGE_ID`.

Для текущих CSV-баз:

- `NOTION_DB_SOURCE_REGISTRY_ID`;
- `NOTION_DB_CLINICAL_FACTS_ID`;
- `NOTION_DB_DECISION_RULES_ID`.

Repository variable:

- `NOTION_VERSION`, например `2026-03-11`.

## Dry-run

1. Откройте GitHub Actions.
2. Выберите `Sync Bion docs to Notion`.
3. Запустите `Run workflow`.
4. Оставьте `dry_run=true`.
5. Обычно включайте `strict_validation=true`, `sync_pages=true`, `sync_databases=true`.
6. `apply_relations=true` имеет смысл после реального CSV import или при наличии state mapping.

Dry-run не пишет в Notion и не сохраняет state.

## Реальный sync

Запускайте только вручную:

1. Проверьте, что базы и relation properties созданы в Notion.
2. Проверьте Secrets и `NOTION_VERSION`.
3. Сначала выполните dry-run.
4. Запустите workflow с `dry_run=false`.
5. Для обновления существующих объектов workflow использует `--update-existing`.

## Artifacts

Workflow загружает artifact `notion-sync-report`:

- `validation.txt`;
- `pages_sync.txt`;
- `databases_sync.txt`;
- `relations_sync.txt`, если relations были включены.

В логах и artifacts не должно быть токенов. Если туда попал реальный ID из `sync_state`, не коммитьте этот файл.

## Ошибки

- Validation error: исправьте CSV/Markdown/YAML metadata.
- 401/403: проверьте token и доступ integration к странице/базам.
- Placeholder database_id: не задан соответствующий `NOTION_DB_*_ID`.
- Property mismatch: схема Notion не соответствует `notion_database_config.yaml`.
