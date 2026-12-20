---
key: SL-65
title: "/version показує встановлений реліз"
areas: [app, docs]
tests: 8
red: 20ca207
pr: https://github.com/vshfrost/slate/pull/179
---

## Done when
**Версія**
- [ ] після `slate install` → `/version` збігається зі `slate --version`
- [ ] після `slate update` → нова версія
- [ ] після повернення на попередню версію → попередня версія
- [ ] образ Docker → версія збірки з `SLATE_VERSION`, як зараз
- [ ] запуск із коду без релізу → `dev`

**Документація**
- [ ] `docs/chat.md` пояснює, звідки береться версія

**Перевірка**
- [ ] `infra/ci/check.sh` проходить

## Назви тестів
- test_version_is_taken_from_installed_release
- test_package_without_release_number_is_dev
- test_package_not_installed_is_dev
- test_chat_version_is_installed_release_after_install
- test_chat_version_is_new_release_after_update
- test_chat_version_is_previous_release_after_rollback
- test_docker_build_version_wins_over_package
- test_run_from_code_without_release_is_dev

## Файли за шарами
- Тести: app/tests/acceptance/test_running_version.py
- Код: app/bootstrap/settings.py, app/bootstrap/version.py
- Документація: docs/chat.md

## Коміти й файли (по порядку)
- 20ca207 `test`: app/bootstrap/version.py, app/tests/acceptance/test_running_version.py
- 269b6e0 `fix`: app/bootstrap/settings.py, app/bootstrap/version.py, docs/chat.md

## Виправлення за рев'ю
- 269b6e0 fix: /version показує версію встановленого релізу

## git show
```
git show 20ca207
git show 269b6e0
```
