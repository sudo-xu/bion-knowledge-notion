# Workflow Codex в этом репозитории

## Что Codex может делать

- править Markdown/CSV/YAML по существующей схеме;
- добавлять dry-run scripts, tests и docs;
- проверять наличие `source_id`, review metadata и fallback;
- готовить PR с техническими изменениями;
- создавать draft для Change Request.

## Что нельзя делегировать без human review

- перевод clinical facts, decision rules, calculators или warnings в `Approved`;
- утверждение диагностических порогов;
- создание patient-facing instructions;
- автоматические рекомендации терапии;
- изменение Approved clinical content без отдельного Change Request;
- удаление source registry entries, на которые ссылаются clinical objects.

## Перед PR

1. Проверить `AGENTS.md`.
2. Не добавлять секреты и реальные Notion IDs.
3. Запустить:

```bash
python scripts/validate_bion_content.py --root . --strict
python scripts/notion_md_importer.py --source ./notion_content/pages --parent-page-id dry_run_page --dry-run
python scripts/notion_csv_to_database.py --source ./notion_content/databases --config ./notion_database_config.example.yaml --dry-run
python -m pytest
```

4. В PR указать, какие clinical facts/rules/calculators затронуты.
5. Если клинические утверждения не менялись, написать это явно.

## Минимальный стиль изменений

Изменения должны быть узкими: не переписывать medical content, не добавлять неисточниковые утверждения, не менять schema без обновления config и docs.
