# Bion Notion Automation Toolkit RU

Набор заготовок для автоматизации заполнения Notion-рабочего пространства Bion: Markdown-страницы, CSV-базы, GitHub Actions, Codex-инструкции и безопасный workflow для научной базы знаний.

## Что автоматизируется

1. Создание дерева страниц Notion из Markdown-документов.
2. Загрузка строк CSV в заранее созданные Notion databases.
3. Повторяемый импорт через GitHub Actions.
4. Работа Codex с репозиторием: правки Markdown, подготовка миграций, контроль качества, но без доступа к секретам напрямую.
5. Защита от медицинской «самоуверенной ерунды»: статусы, source_id, review flow, запрет на утверждение клинических правил без научной проверки.

## Минимальная схема

```text
GitHub repository
├── notion_content/
│   ├── pages/                  # Markdown-страницы для Notion
│   └── databases/              # CSV для Notion databases
├── scripts/
│   ├── notion_md_importer.py
│   └── notion_csv_to_database.py
├── .github/workflows/
│   └── notion_sync.yml
├── AGENTS.md                   # правила для Codex
└── notion_database_config.yaml # database IDs и типы свойств
```

## Быстрый запуск локально

1. Создайте Notion integration или personal access token.
2. Поделитесь корневой страницей Notion с integration.
3. Получите ID корневой страницы.
4. Установите зависимости:

```bash
pip install -r requirements.txt
```

5. Настройте переменные окружения:

```bash
export NOTION_TOKEN="secret_xxx"
export NOTION_PARENT_PAGE_ID="xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
export NOTION_VERSION="2026-03-11"
```

6. Импортируйте Markdown:

```bash
python scripts/notion_md_importer.py \
  --source ./notion_content/pages \
  --parent-page-id "$NOTION_PARENT_PAGE_ID" \
  --state ./sync_state_pages.json
```

7. Импортируйте CSV в существующие базы:

```bash
python scripts/notion_csv_to_database.py \
  --source ./notion_content/databases \
  --config ./notion_database_config.yaml \
  --state ./sync_state_databases.json
```

## Что важно

- Токен Notion нельзя хранить в коде.
- Codex не должен менять клинические утверждения в статусе `Approved` без создания change request.
- Для медицинских материалов обязательны source_id, дата проверки, уровень доказательности и статус научного ревью.
- API Notion имеет лимиты, поэтому скрипты используют батчи и обработку `429`.
- Relations между базами лучше проставлять отдельным вторым проходом после создания страниц, иначе будет классическая инженерная комедия: ссылки нужны на объекты, которых ещё нет.

## Рекомендованный процесс команды

1. Научная команда правит Markdown/CSV в GitHub.
2. Codex помогает привести материалы к шаблону и проверить структуру.
3. Pull Request проходит ревью научной и технической командой.
4. GitHub Actions запускает импорт в Notion после merge или вручную.
5. Notion становится витриной для чтения, а GitHub остаётся источником правды.

