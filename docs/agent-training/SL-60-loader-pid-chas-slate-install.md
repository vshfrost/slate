---
key: SL-60
title: "Лоадер під час slate install"
areas: [app, docs]
tests: 11
red: 38d3ec0
pr: https://github.com/vshfrost/slate/pull/174
---

## Done when
**Термінал**
- [ ] крок триває → анімований лоадер із номером кроку й назвою сервісу
- [ ] крок завершився → один рядок: «готово», «пропущено» або «помилка»
- [ ] крок упав або натиснуто Ctrl+C → анімація зупиняється, курсор видно, текст помилки не перекрито

**Не термінал**
- [ ] вивід у файл, pipe або CI → звичайні рядки без анімації й керівних символів

**Документація**
- [ ] `docs/install.md` описує новий вивід

**Перевірка**
- [ ] `infra/ci/check.sh` проходить

## Назви тестів
- test_running_step_shows_spinner_with_step_number_and_service_name
- test_spinner_changes_frame_while_step_runs
- test_finished_step_leaves_one_line_with_result
- test_full_install_leaves_one_line_per_step_with_done_or_skipped
- test_failed_step_stops_animation_shows_cursor_and_keeps_error_visible
- test_ctrl_c_during_step_stops_animation_and_shows_cursor
- test_closed_background_loader_writes_nothing_more
- test_output_to_file_or_pipe_has_no_loader
- test_dumb_terminal_has_no_loader
- test_real_terminal_gets_loader
- test_without_loader_progress_is_plain_lines_without_control_characters

## Файли за шарами
- Тести: app/tests/unit/application/test_install_loader.py
- Код: app/application/install/loader.py, app/application/install/run.py, app/bootstrap/cli.py, app/infrastructure/system/terminal_loader.py
- Документація: docs/install.md

## Коміти й файли (по порядку)
- 38d3ec0 `test`: app/application/install/loader.py, app/application/install/run.py, app/tests/unit/application/test_install_loader.py
- dda1ab3 `feat`: app/application/install/loader.py, app/application/install/run.py, app/bootstrap/cli.py, docs/install.md
- 4c85ce5 `refactor`: app/application/install/loader.py, app/bootstrap/cli.py, app/infrastructure/system/terminal_loader.py
- 6c0e22e `test`: app/tests/unit/application/test_install_loader.py
- 353aa8e `refactor`: app/bootstrap/cli.py, app/infrastructure/system/terminal_loader.py
- 4ca9344 `test`: app/tests/unit/application/test_install_loader.py
- 2629f4b: app/application/install/steps.py, app/application/ports/host.py, app/application/setup/webhook.py, app/infrastructure/setup/jellyfin_plugins.py, app/infrastructure/setup/prowlarr.py, app/infrastructure/system/host.py, app/tests/acceptance/features/doctor_services.feature, app/tests/acceptance/features/install_all_failures.feature … ще 17

## Виправлення за рев'ю
—

## git show
```
git show 38d3ec0
git show dda1ab3
git show 4c85ce5
git show 6c0e22e
git show 353aa8e
git show 4ca9344
git show 2629f4b
```
