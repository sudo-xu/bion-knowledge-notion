# Настройка Notion для автоматического заполнения

## 1. Создать integration

1. Открыть Notion Developer portal.
2. Создать internal connection для workspace Bion.
3. Выдать capability для чтения/создания/обновления контента.
4. Скопировать installation access token.
5. Сохранить токен только в переменной окружения или GitHub Secret.

## 2. Поделиться корневой страницей

Создайте страницу, например `Bion Knowledge Base`. В меню страницы добавьте созданную integration через `Add connections`. Без этого API будет получать 403/404, и это будет не магия, а просто отсутствие доступа.

## 3. Получить ID страницы

ID обычно есть в URL страницы. Уберите дефисы или оставьте как есть: скрипты нормализуют ID.

## 4. Создать базы для CSV

Создайте базы:

- Source Registry
- Clinical Facts
- Decision Rules
- Calculators
- Review Tasks
- Change Requests
- Risk Register
- Glossary
- QA Test Cases
- Release Log

Затем впишите их database IDs в `notion_database_config.yaml`.

## 5. Проверить доступ

Запустите dry-run:

```bash
python scripts/notion_md_importer.py --source ./notion_content/pages --parent-page-id "$NOTION_PARENT_PAGE_ID" --dry-run
```

Затем реальный импорт:

```bash
python scripts/notion_md_importer.py --source ./notion_content/pages --parent-page-id "$NOTION_PARENT_PAGE_ID"
```
