---
key: SL-111
title: "Prowlarr із кабінету"
areas: [app, docs, e2e, infra, web]
tests: 32
red: 0cf7e85
pr: https://github.com/vshfrost/slate/pull/280
---

## Done when
- [ ] натискання в кабінеті → Prowlarr у новій вкладці без другого входу
- [ ] додати, змінити, перевірити й видалити трекер → працює; налаштування теж
- [ ] без натискання → адреса Prowlarr закрита; порт 9696 закритий завжди
- [ ] вкладку закрито, борда відкрита → доступ закривається до 10 с
- [ ] закрито все чи комп'ютер вимкнено → доступ закривається до 3 хв
- [ ] вкладка Prowlarr відкрита довго → доступ не зникає, поки відкрита борда, навіть коли кабінет закрито
- [ ] дві людини відкрили → закриття однієї вкладки не закриває іншу
- [ ] доступ має лише браузер, де натиснули
- [ ] Prowlarr не працює → зрозумілий текст; пошук не переривається
- [ ] ключа API й пароля Prowlarr нема в адресі, відповідях борди й логах
- [ ] `docs/setup.md`, `docs/prowlarr-board.md` оновлено

**Перевірка**
- [ ] `infra/ci/check.sh` проходить

## Назви тестів
- test_nobody_has_access_before_the_click
- test_granted_browser_has_access
- test_other_key_has_no_access
- test_closed_access_is_closed
- test_closing_twice_is_fine
- test_without_signal_access_lasts_just_under_three_minutes
- test_signal_extends_access_by_three_minutes
- test_signals_keep_access_open_for_hours
- test_signal_after_expiry_does_not_reopen_access
- test_signal_for_unknown_key_is_refused
- test_each_click_gets_its_own_key
- test_closing_one_browser_leaves_the_other_open
- test_signal_of_one_browser_does_not_extend_the_other
- без натискання адреса Prowlarr закрита, а Prowlarr нічого не бачить
- натискання → Prowlarr без другого входу; закриття → знову закрито
- тіло й метод доходять до Prowlarr, а пароль slate до браузера — ні
- кабінет каже, що Prowlarr з борди доступний, і не віддає ключів
- налаштування лише для перегляду: єдина кнопка кабінету — Prowlarr, полів нема
- картка Prowlarr — кнопка з описом, не посилання з адресою
- без натискання нічого не питає в Prowlarr і не відкриває вкладок
- натискання відкриває нову вкладку одразу, просить доступ і спрямовує вкладку на адресу Prowlarr
- адреса Prowlarr не містить ключа API чи пароля
- поки вкладка відкрита, борда регулярно подає сигнал: не рідше разу на хвилину
- вкладку закрито → доступ закривається протягом 10 с і сигнали припиняються
- кабінет закрито, борда відкрита, вкладка Prowlarr відкрита → сигнали тривають
- повторне натискання, поки вкладка відкрита, повертає до неї і не просить новий доступ
- після закриття вкладки натискання відкриває нову і просить новий доступ
- Prowlarr не працює → текст від slate, порожня вкладка закривається, сигналів нема
- slate не відповів → зрозумілий текст замість мовчання
- браузер не дав відкрити вкладку → про це сказано, доступ не просять
- доступ закрито на сервері (сигнал → 404) → сигнали припиняються, людина знає, що робити
- slate не може увійти в Prowlarr сам → кнопки нема, є команда slate prowlarr

## Файли за шарами
- Тести: app/tests/acceptance/features/board_prowlarr.feature, app/tests/acceptance/features/prowlarr_closed.feature, app/tests/acceptance/test_board_prowlarr.py, app/tests/acceptance/test_prowlarr_closed.py, app/tests/support/prowlarr_web.py, app/tests/unit/application/test_prowlarr_board_access.py, e2e/tests/prowlarr-board.spec.ts, web/tests/account.test.tsx, web/tests/prowlarr.test.tsx
- Код: app/application/ports/prowlarr_board.py, app/application/prowlarr_board/__init__.py, app/application/prowlarr_board/access.py, app/application/prowlarr_board/board.py, app/application/setup/steps.py, app/bootstrap/api.py, app/bootstrap/container.py, app/bootstrap/settings.py, app/infrastructure/http/board_account.py, app/infrastructure/http/board_prowlarr.py, app/infrastructure/http/prowlarr_proxy.py, app/infrastructure/media/prowlarr_web.py … ще 7
- Конфіг: infra/compose.e2e.yaml, infra/compose.yaml
- Документація: docs/README.md, docs/prowlarr-board.md, docs/search.md, docs/setup.md, docs/web.md

## Коміти й файли (по порядку)
- 0cf7e85 `test`: app/application/ports/prowlarr_board.py, app/application/prowlarr_board/__init__.py, app/application/prowlarr_board/access.py, app/application/prowlarr_board/board.py, app/bootstrap/api.py, app/bootstrap/container.py, app/bootstrap/settings.py, app/infrastructure/media/prowlarr_web.py … ще 11
- 089ea5b `feat`: app/application/ports/prowlarr_board.py, app/application/prowlarr_board/access.py, app/application/prowlarr_board/board.py, app/bootstrap/api.py, app/bootstrap/container.py, app/bootstrap/settings.py, app/infrastructure/http/board_account.py, app/infrastructure/http/board_prowlarr.py … ще 2
- 13b0b12 `feat`: web/src/account/AccountPage.tsx, web/src/account/types.ts, web/src/prowlarr/ProwlarrAccess.tsx, web/src/routes.tsx
- d588e59 `feat`: app/application/setup/steps.py, app/bootstrap/api.py, app/bootstrap/settings.py, infra/compose.e2e.yaml, infra/compose.yaml, infra/e2e.env
- 408d1f4 `docs`: docs/README.md, docs/prowlarr-board.md, docs/search.md, docs/setup.md, docs/web.md
- a4e2d8c `feat`: app/application/setup/steps.py
- cd2610a `fix`: app/application/setup/steps.py

## Виправлення за рев'ю
- cd2610a fix: SL-111 повідомлення майстра про закритий порт проксі збігається зі специфікацією

## git show
```
git show 0cf7e85
git show 089ea5b
git show 13b0b12
git show d588e59
git show 408d1f4
git show a4e2d8c
git show cd2610a
```
