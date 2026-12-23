---
key: SL-120
title: "qBittorrent із кабінету"
areas: [app, docs, e2e, infra, web]
tests: 22
red: c2b5631
pr: https://github.com/vshfrost/slate/pull/281
---

## Done when
- [ ] натискання в кабінеті → qBittorrent у новій вкладці без другого входу
- [ ] перегляд черги, пауза й продовження, обмеження швидкості → працюють
- [ ] налаштування qBittorrent через борду закриті: екран не відкривається, прямий запит → відмова сервера
- [ ] дозволено лише перелічене вище; решта дій, зокрема плагіни пошуку, → відмова сервера
- [ ] без натискання → адреса закрита; власний порт qBittorrent закритий завжди
- [ ] доступ відкривається, тримається й закривається за тими самими правилами, що для Prowlarr (SL-111)
- [ ] qBittorrent не працює → зрозумілий текст
- [ ] пароля й сесії qBittorrent нема в адресі, відповідях борди й логах
- [ ] `docs/setup.md`, `docs/web.md` оновлено

**Перевірка**
- [ ] `infra/ci/check.sh` проходить

## Назви тестів
- test_listed_action_is_allowed
- test_everything_else_is_denied
- test_query_does_not_change_the_decision
- без натискання адреса qBittorrent закрита, а qBittorrent нічого не бачить
- натискання → qBittorrent без другого входу; закриття → знову закрито
- пауза й ліміт швидкості доходять до qBittorrent, а налаштування й плагіни пошуку — ні
- кабінет каже, що qBittorrent з борди доступний, і не віддає пароля
- налаштування лише для перегляду: кнопки кабінету лише відкривають Prowlarr і qBittorrent, полів нема
- картка qBittorrent — кнопка з описом, не посилання з адресою
- без натискання нічого не питає в qBittorrent і не відкриває вкладок
- натискання відкриває нову вкладку одразу, просить доступ і спрямовує вкладку на адресу qBittorrent
- адреса qBittorrent не містить пароля чи сесії
- поки вкладка відкрита, борда регулярно подає сигнал: не рідше разу на хвилину
- вкладку закрито → доступ закривається протягом 10 с і сигнали припиняються
- кабінет закрито, вкладка qBittorrent відкрита → сигнали тривають
- повторне натискання, поки вкладка відкрита, повертає до неї і не просить новий доступ
- qBittorrent і Prowlarr відкриті разом: закриття однієї вкладки не чіпає доступ до другої
- qBittorrent не працює → текст від slate, порожня вкладка закривається, сигналів нема
- slate не відповів → зрозумілий текст замість мовчання
- браузер не дав відкрити вкладку → про це сказано, доступ не просять
- доступ закрито на сервері (сигнал → 404) → сигнали припиняються, людина знає, що робити
- slate не знає пароля qBittorrent → кнопки нема, є команда slate setup qbittorrent

## Файли за шарами
- Тести: app/tests/acceptance/features/board_qbittorrent.feature, app/tests/acceptance/features/setup_qbittorrent.feature, app/tests/acceptance/test_board_qbittorrent.py, app/tests/acceptance/test_setup_qbittorrent.py, app/tests/support/qbittorrent_web.py, app/tests/unit/application/test_qbittorrent_policy.py, e2e/tests/qbittorrent-board.spec.ts, web/tests/account.test.tsx, web/tests/prowlarr.test.tsx, web/tests/qbittorrent.test.tsx
- Код: app/application/ports/qbittorrent_board.py, app/application/qbittorrent_board/__init__.py, app/application/qbittorrent_board/board.py, app/application/qbittorrent_board/policy.py, app/application/setup/qbittorrent_conf.py, app/application/setup/steps.py, app/bootstrap/api.py, app/bootstrap/container.py, app/bootstrap/settings.py, app/infrastructure/http/board_account.py, app/infrastructure/http/board_prowlarr.py, app/infrastructure/http/board_qbittorrent.py … ще 14
- Конфіг: infra/compose.e2e.yaml, infra/compose.yaml
- Документація: docs/README.md, docs/prowlarr-board.md, docs/qbittorrent-board.md, docs/setup.md, docs/web.md

## Коміти й файли (по порядку)
- c2b5631 `test`: app/application/ports/qbittorrent_board.py, app/application/qbittorrent_board/__init__.py, app/application/qbittorrent_board/policy.py, app/bootstrap/api.py, app/bootstrap/settings.py, app/tests/acceptance/features/board_qbittorrent.feature, app/tests/acceptance/features/setup_qbittorrent.feature, app/tests/acceptance/test_board_qbittorrent.py … ще 9
- 67f04a0 `feat`: app/application/qbittorrent_board/board.py, app/application/qbittorrent_board/policy.py, app/bootstrap/api.py, app/bootstrap/container.py, app/bootstrap/settings.py, app/infrastructure/http/board_account.py, app/infrastructure/http/board_prowlarr.py, app/infrastructure/http/board_qbittorrent.py … ще 4
- 62c7fcd `feat`: app/application/setup/qbittorrent_conf.py, app/application/setup/steps.py, infra/.env.example, infra/compose.e2e.yaml, infra/compose.yaml, infra/e2e.env
- 2843cd0 `feat`: web/src/access/ServiceAccess.tsx, web/src/account/AccountPage.tsx, web/src/account/types.ts, web/src/prowlarr/ProwlarrAccess.tsx, web/src/qbittorrent/QBittorrentAccess.tsx, web/src/routes.tsx
- de070e2 `test`: web/tests/account.test.tsx
- a736612 `docs`: docs/README.md, docs/prowlarr-board.md, docs/qbittorrent-board.md, docs/setup.md, docs/web.md
- 2649f24 `test`: e2e/tests/qbittorrent-board.spec.ts
- fdb642c `fix`: app/application/qbittorrent_board/policy.py, docs/qbittorrent-board.md
- 6afa1ce `test`: app/tests/unit/application/test_qbittorrent_policy.py

## Виправлення за рев'ю
- fdb642c fix: SL-120 перелік дозволених адрес збігається зі справжнім qBittorrent: панелі черги й вікна швидкості (4.6, 5.x)

## git show
```
git show c2b5631
git show 67f04a0
git show 62c7fcd
git show 2843cd0
git show de070e2
git show a736612
git show 2649f24
git show fdb642c
git show 6afa1ce
```
