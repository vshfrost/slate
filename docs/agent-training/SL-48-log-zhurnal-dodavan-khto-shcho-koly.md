---
key: SL-48
title: "/log — журнал додавань: хто, що, коли"
areas: [app, docs, e2e]
tests: 13
red: 741636e
pr: https://github.com/vshfrost/slate/pull/114
---

## Done when
- [ ] `/log` → записи `views`, найновіші першими: хто (імʼя з чату), назва, ▶️ стрім чи ⬇️ скачування, якість, коли — BDD
- [ ] `/log` доступний усім у чаті, не лише admin — test
- [ ] Сторінки «▶️ ◀️» — як у `/watched` — test
- [ ] Людина ще не писала в чат → замість імені її роль — test
- [ ] `/log <назва>` більше не створює запис переглянутого — test

## Назви тестів
- Журнал /log: порожній
- Журнал /log: стрім показано з іменем із чату, назвою, способом, якістю й часом
- Журнал /log: скачування позначено ⬇️
- Журнал /log: найновіші першими
- Журнал /log: доступний user, не лише admin
- Журнал /log: людину, що ще не писала в чат, названо роллю
- Журнал /log: перша сторінка — останні 20, гортання туди й назад
- Журнал /log: рівно 20 записів — без гортання
- Журнал /log: довгі назви й якість вміщуються в одне повідомлення
- Журнал /log: хибні дані гортання не виконуються
- Журнал /log: текст після команди не записує переглянуте
- test_log_journal_is_open_to_user
- /log показує стрім у журналі всім у чаті, а в /watched його нема

## Коміти й файли (по порядку)
- 741636e `test`: app/application/chat/use_cases.py, app/application/watched/clicks.py, app/application/watched/journal.py, app/tests/acceptance/features/chat_access.feature, app/tests/acceptance/features/log_journal.feature, app/tests/acceptance/features/watched_list.feature, app/tests/acceptance/test_watched.py, app/tests/support/watched.py, app/tests/unit/domain/identity/test_roles_and_access.py, e2e/support/stream.ts, e2e/tests/chat-logs.spec.ts, e2e/tests/stream.spec.ts, e2e/tests/watched.spec.ts
- e09eaad `feat`: app/application/chat/use_cases.py, app/application/ports/viewing.py, app/application/watched/clicks.py, app/application/watched/journal.py, app/application/watched/log.py, app/application/watched/replies.py, app/bootstrap/container.py, app/domain/identity/access.py, app/infrastructure/db/viewing/repository.py
- 0f08132 `docs`: docs/README.md, docs/watched.md

## Виправлення за рев'ю
—

## git show
```
git show 741636e
git show e09eaad
git show 0f08132
```
