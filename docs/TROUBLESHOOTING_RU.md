# Troubleshooting Notion sync

## 401 Notion

Проверьте `NOTION_TOKEN`. Не печатайте token в логах. Если token менялся, обновите GitHub Secret и повторите dry-run.

## 403 или 404 Notion

Обычно integration не имеет доступа к page/database. Откройте root page или database в Notion и добавьте integration через `Add connections`.

## 429 rate limit

Скрипты читают `Retry-After` и повторяют запрос. Если rate limit сохраняется, уменьшите объём одного запуска или разделите pages/databases на разные workflow runs.

## Database property mismatch

Сверьте CSV columns, `notion_database_config.yaml` и свойства базы в Notion. Типы должны совпадать: `title`, `rich_text`, `select`, `multi_select`, `status`, `url`, `date`, `checkbox`, `number`.

## Duplicate pages

Проверьте state file. Повторный запуск без state не может знать старые Notion page IDs. Для обновления используйте `--update-existing` и не удаляйте state между production runs.

## Missing state mapping

Relations second pass зависит от `sync_state_databases.json`. Сначала выполните CSV import. Dry-run не сохраняет state, поэтому relations dry-run без state покажет warnings.

## Relation target not found

Проверьте:

- target row есть в CSV;
- target row был импортирован;
- `unique_key_column` в config соответствует CSV;
- state содержит `database_name`, `unique_key`, `notion_page_id`.

Скрипт не падает молча: он выводит warning с именем relation и отсутствующим target.
