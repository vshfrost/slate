---
key: SL-167
title: "Питання [Y/n]: Enter — так, Esc — ні"
areas: [app, docs]
tests: 15
red: eef5107
pr: https://github.com/vshfrost/slate/pull/375
---

## Done when
- [ ] порожній Enter → «так» (тест)
- [ ] Esc → «ні» одразу, без Enter (тест)
- [ ] `Y`, `y`, `yes` → «так»; `n`, `no` → «ні» (тест)
- [ ] `так`, `т`, `ні` чи інше → пояснення, що ввести, і питання ще раз (тест)
- [ ] стрілки та інші клавіші, що надсилають послідовність з Esc, → не «ні» (тест)
- [ ] усі питання мають підказку `[Y/n]`, зокрема про новий пароль для `tv`, підключення Telegram і перенесення даних зі старого агента (тест)
- [ ] з підказки видно, що Esc означає «ні» (тест)
- [ ] Ctrl+C чи збій під час питання → термінал у звичайному стані (тест)
- [ ] термінал не інтерактивний → `y`, `n`, `yes`, `no` рядком працюють (тест)
- [ ] автоматична установка без відповіді на питання → те саме значення, що й зараз (тест)
- [ ] `docs/setup.md` описує нові відповіді

**Перевірка**
- [ ] CI на GitHub зелений; локально повний набір не запускаємо

## Назви тестів
- test_unanswered_question_keeps_its_default
- test_answer_from_file_wins_over_default
- test_enter_gives_empty_answer
- test_typed_letters_come_back_without_enter_char
- test_lone_esc_answers_at_once_without_enter
- test_arrows_and_other_escape_sequences_are_not_esc
- test_arrow_between_letters_is_dropped
- test_backspace_removes_last_letter
- test_question_is_shown_before_waiting
- test_terminal_is_back_to_normal_after_answer
- test_ctrl_c_raises_and_terminal_is_back_to_normal
- test_terminal_closed_while_waiting_raises_eof
- test_failure_while_waiting_leaves_terminal_normal
- test_not_a_terminal_reads_a_line_as_before
- test_not_a_terminal_without_answer_is_empty_enter

## Файли за шарами
- Тести: app/tests/acceptance/features/setup_prompts.feature, app/tests/acceptance/features/setup_prompts_letters.feature, app/tests/acceptance/test_setup_prompts.py, app/tests/unit/test_scripted_confirm.py, app/tests/unit/test_setup_keys.py
- Код: app/bootstrap/cli.py, app/infrastructure/setup/keys.py, app/infrastructure/setup/prompts.py
- Документація: docs/setup.md

## Коміти й файли (по порядку)
- eef5107 `test`: app/infrastructure/setup/keys.py, app/infrastructure/setup/prompts.py, app/tests/acceptance/features/setup_prompts.feature, app/tests/acceptance/test_setup_prompts.py, app/tests/unit/test_setup_keys.py
- bb9526a `feat`: app/bootstrap/cli.py, app/infrastructure/setup/keys.py, app/infrastructure/setup/prompts.py
- 3767638 `feat`: app/infrastructure/setup/keys.py
- b9e8bd5 `docs`: docs/setup.md
- 5794540 `test`: app/tests/acceptance/features/setup_prompts.feature, app/tests/acceptance/features/setup_prompts_letters.feature, app/tests/acceptance/test_setup_prompts.py, app/tests/unit/test_scripted_confirm.py, app/tests/unit/test_setup_keys.py

## Виправлення за рев'ю
—

## git show
```
git show eef5107
git show bb9526a
git show 3767638
git show b9e8bd5
git show 5794540
```
