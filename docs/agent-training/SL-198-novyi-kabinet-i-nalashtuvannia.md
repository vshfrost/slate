---
key: SL-198
title: "Новий кабінет і налаштування"
areas: [docs, web]
tests: 98
red: 057b150
pr: https://github.com/vshfrost/slate/pull/439
---

## Done when
- [ ] огляд: чотири сервіси, вільне місце, ліміт і наступні перевірки (тест)
- [ ] сервіс не працює → причина в його блоці, решта кабінету працює (тест)
- [ ] мови: додати, прибрати, змінити порядок перетягуванням і клавіатурою; останню прибрати не можна (тест)
- [ ] розклад: додати, змінити, прибрати час у форматі 24 год; хоча б один лишається (тест)
- [ ] трекери: увімкнути чи вимкнути; додавання та вхід відкривають Prowlarr (тест)
- [ ] Prowlarr не відповідає → трекери змінити не можна, інші розділи можна (тест)
- [ ] ліміт, бітрейт, Dolby Vision, ремукс, перетворення, мінімальна якість та екранки зберігаються (тест)
- [ ] хибне значення → пояснення, збереження вимкнено (тест)
- [ ] вихід із незбереженими змінами → залишитися, відкинути або зберегти (тест)
- [ ] налаштування змінили деінде → конфлікт, введене не губиться (тест)
…

## Назви тестів
- огляд: чотири сервіси, у кожного плитка зі станом
- огляд: показує версію slate
- огляд: вільне місце на диску, ліміт, зайняте й смуга
- огляд: дробові гігабайти пишуться з комою, невідоме вільне місце так і названо
- огляд: наступні перевірки листа й серій — дата й час із відповіді сервера
- огляд: час перевірки береться з відповіді як є, без зсуву на пояс браузера
- сервіс не відповідає → причина в його блоці, решта кабінету працює
- сервіс не налаштовано чи потрібен вхід → у блоці стан і що зробити
- збій qBittorrent → текст збою в його блоці, місце «невідоме», решта плиток працює
- кілька сервісів не працюють → кожен каже про себе, кабінет відкривається
- огляд — лише перегляд: полів і посилань на сервіси в ньому нема
- шестерня відкриває налаштування, «Огляд» повертає огляд
- огляд читає налаштування лише тоді, коли відкрито налаштування
- порядок плиток не залежить від порядку у відповіді: плитки йдуть у порядку Jellyfin, TorrServer, Prowlarr, qBittorrent
- огляд: шестерня доступна з клавіатури, Enter відкриває налаштування, фокус видно
- розділи перемикаються з клавіатури: Tab доходить до індексу, Enter відкриває розділ
- Tab проходить усі керування розділу по черзі, і в кожного видно фокус
- усі дії з клавіатури: перевпорядкувати мову, змінити час і зберегти
- у питанні про вихід фокус у вікні, Tab не виходить за нього, Escape повертає фокус на кнопку
- кнопки-значки мають назви, іконки приховані від скрінрідера, у кабінеті й усіх розділах
- цілі для дотику в кабінеті від 44×44, на 834×1194 і 1194×834
- кабінет без горизонтального прокручування
- ${String(size.width)}×${String(size.height)}: огляд і кожен із шести розділів
- збереження
- без змін «Зберегти» вимкнено й нічого не надсилає
- ліміт, бітрейт, Dolby Vision, ремукс, перетворення, мінімальна якість та екранки йдуть одним запитом із ревізією
- мови, час розкладу й трекери йдуть у запиті в чинному порядку
- після збереження форма показує відповідь сервера, наступна правка йде з новою ревізією
- Prowlarr не відповідає → решту зберегти можна, перелік вимкнених трекерів не надсилається
- збереження не вдалося через збій сервера → повідомлення, правки лишаються
… ще 68

## Файли за шарами
- Тести: web/tests/browser/access.spec.ts, web/tests/browser/account.spec.ts, web/tests/browser/cabinet-keyboard.spec.ts, web/tests/browser/layout.spec.ts, web/tests/browser/section-states.spec.ts, web/tests/browser/settings-save.spec.ts, web/tests/browser/settings-sections.spec.ts, web/tests/browser/support/account.ts
- Код: web/src/account/AccountPage.tsx, web/src/account/Facts.tsx, web/src/account/Overview.tsx, web/src/account/SettingsView.tsx, web/src/account/draft.ts, web/src/account/sections/Download.tsx, web/src/account/sections/Playback.tsx, web/src/account/sections/Schedule.tsx … ще 6
- Документація: docs/setup.md, docs/web.md

## Коміти й файли (по порядку)
- 057b150 `test`: web/tests/browser/access.spec.ts, web/tests/browser/account.spec.ts, web/tests/browser/cabinet-keyboard.spec.ts, web/tests/browser/layout.spec.ts, web/tests/browser/section-states.spec.ts, web/tests/browser/settings-save.spec.ts … ще 3
- 2763ff5 `feat`: web/src/account/AccountPage.tsx, web/src/account/Facts.tsx, web/src/account/Overview.tsx, web/src/account/SettingsForm.tsx, web/src/account/SettingsView.tsx, web/src/account/draft.ts … ще 9
- cfcf4ac `docs`: docs/setup.md, docs/web.md
- 2c60e71 `test`: web/tests/browser/account.spec.ts, web/tests/browser/support/account.ts
- 0f16872 `docs`: docs/web.md
- c0e2c59 `test`: web/tests/browser/settings-save.spec.ts, web/tests/browser/settings-sections.spec.ts
- b169bc0 `fix`: web/src/account/SettingsView.tsx
- 86f6d84 `docs`: docs/web.md

## Виправлення за рев'ю
- b169bc0 fix: кабінет — «Зберегти» при переході через меню веде далі через blocker.proceed (SL-198)

## git show
```
git show 057b150
git show 2763ff5
git show cfcf4ac
git show 2c60e71
git show 0f16872
git show c0e2c59
git show b169bc0
git show 86f6d84
```
