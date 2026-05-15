# Scientific review

## Статусы

- `Draft` — черновик.
- `Needs source` — нет достаточного источника.
- `Needs scientific review` — источник есть, требуется научная проверка.
- `Needs clinical validation` — потенциально клинически значимое правило или инструкция требует валидации.
- `Needs technical review` — требуется проверка реализации или схемы.
- `Approved` — принято после human review.
- `Deprecated` — больше не используется.

## Требования к источникам

Каждый clinical/scientific объект должен иметь:

- `source_id`;
- ссылку через Source Registry или `source_url`;
- `last_verified_at` или эквивалентную дату проверки;
- `status`;
- `owner`;
- `reviewer` или `NEEDS_REVIEWER`;
- `evidence_level` или `NEEDS_EVIDENCE_GRADING`.

Большие фрагменты guidelines и copyrighted материалов не копируются. Используются краткие собственные формулировки и ссылки на source registry.

## Clinical facts

Clinical fact фиксирует проверяемое утверждение, а не рекомендацию лечения. Для `Approved` reviewer обязателен и не может быть `NEEDS_REVIEWER`.

## Decision rules

Decision rule должен иметь:

- source mapping;
- статус review;
- owner/reviewer;
- fallback outcome `insufficient_data`.

Правило не должно автоматически назначать терапию без статуса `Needs clinical validation`.

## Calculators

Calculator должен иметь source mapping, дату проверки, owner/reviewer, evidence grading и явные ограничения. Если расчёт влияет на клиническое решение, статус не должен быть `Approved` без human clinical validation.

## Blockers

- clinical object без source_id;
- `Approved` без reviewer;
- decision rule без `insufficient_data`;
- реальный token/key/page ID в репозитории;
- изменение Approved clinical content без Change Request;
- property/schema mismatch без обновления `notion_database_config.yaml`.
