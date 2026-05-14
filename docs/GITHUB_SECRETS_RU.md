# GitHub Secrets для Notion Sync

Добавьте в repository secrets:

- `NOTION_TOKEN` — токен Notion integration или PAT.
- `NOTION_PARENT_PAGE_ID` — ID корневой страницы Notion.

Добавьте в repository variables:

- `NOTION_VERSION` — версия API, например `2026-03-11`.

Не добавляйте секреты в `.env`, если файл может попасть в Git. `.env.example` можно хранить, реальные значения — нельзя. Да, это очевидно, но именно очевидное чаще всего потом лежит в публичном репозитории и машет всем привет.

## Проверка workflow

1. Откройте GitHub Actions.
2. Выберите `Sync Bion docs to Notion`.
3. Запустите вручную с `dry_run=true`.
4. Проверьте логи.
5. Запустите с `dry_run=false`.
