---
key: SL-199
title: "Новий лист очікування"
areas: [app, docs, web]
tests: 76
red: 4365bcd
pr: https://github.com/vshfrost/slate/pull/443
---

## Done when
- [ ] групи з кількістю; тайтл видно у своїй групі (тест)
- [ ] «Потрібне рішення» → лише коли slate справді чекає на людину; додана версія → «Шукаємо краще» (тест)
- [ ] відлік іде за розкладом; клік по ньому відкриває розклад (тест)
- [ ] умови: роздільність, діапазон, джерело, мови, сезон, автододавання; у кожній категорії лишається хоча б одне значення (тест)
- [ ] «Зберегти» зберігає умови; чужа зміна → конфлікт, введене не губиться (тест)
- [ ] незбережені зміни → «Перевірити зараз» показує, що спершу збереже їх (тест)
- [ ] закриття чи зміна сезону з незбереженими змінами → питання (тест)
- [ ] перевірка триває → видно хід, повторно не запускається (тест)
- [ ] знайдено без автододавання → версія, «Додати» і «Ще чекаємо» (тест)
- [ ] помилка → конкретна причина й повтор; для місця — скільки бракує (тест)
…

## Назви тестів
- перевірка триває
- видно хід, а «Перевірити зараз» не запускає другу перевірку
- натиснули «Перевірити зараз» — запит один, далі видно хід, а потім кінець
- перевірка вже триває на сервері (409) — пояснення, а не друга
- знайдено без автододавання
- показує знайдену версію, «Додати» і «Ще чекаємо»
- «Додати» ставить цю версію так, як її знайдено
- «Ще чекаємо» повертає запис у «Очікуємо»
- не знайдено — цих кнопок нема
- «Додати» не вдалося — причина, кнопки лишаються
- помилка
- називає причину й дає повторити
- для місця: скільки бракує
- перевірка не вдалася (Prowlarr мовчить) — причина й повтор
- без помилки «Повторити» нема
- нема жодної мови запису в налаштуваннях — просить вибрати мову
- «Припинити стеження»
- питає підтвердження на тому самому місці, нічого не зсуваючи
- «Скасувати» повертає кнопки й нічого не шле
- підтвердження прибирає лише запис листа: додана роздача лишається
- не вдалося — причина на місці, запис лишається
- повернення туди, звідки відкрито
- з листа: адреса тримає відкритий запис, закриття лишає ту саму групу
- з картки: умови відкриваються поверх листа, закриття повертає на картку
- з пошуку на стіні: закриття повертає на стіну, пошук лишається
- запису нема (вже прибрано) — пояснення й «Закрити», а не порожнє вікно
- розміри без горизонтального прокручування
- ${String(size.width)}×${String(size.height)}: лист і конструктор
- клавіатура й назви
- усе в листі досяжне Tab: групи, відлік, постери
… ще 46

## Файли за шарами
- Тести: app/tests/acceptance/features/board_waitlist.feature, app/tests/acceptance/test_board_waitlist.py, web/tests/browser/collection-search.spec.ts, web/tests/browser/components.spec.ts, web/tests/browser/support/test.ts, web/tests/browser/support/waitlist.ts, web/tests/browser/waitlist-actions.spec.ts, web/tests/browser/waitlist-conditions.spec.ts … ще 3
- Код: app/infrastructure/http/board_waitlist.py, web/src/Wall.tsx, web/src/account/AccountPage.tsx, web/src/account/SettingsView.tsx, web/src/styles.css, web/src/title/FoundActions.tsx, web/src/ui/Window.tsx, web/src/waitlist/Builder.tsx … ще 6
- Документація: docs/waitlist.md, docs/web.md

## Коміти й файли (по порядку)
- 4365bcd `test`: web/tests/browser/collection-search.spec.ts, web/tests/browser/components.spec.ts, web/tests/browser/support/test.ts, web/tests/browser/support/waitlist.ts, web/tests/browser/waitlist-actions.spec.ts, web/tests/browser/waitlist-conditions.spec.ts … ще 3
- e40a5f0 `feat`: web/src/Wall.tsx, web/src/account/AccountPage.tsx, web/src/account/SettingsView.tsx, web/src/styles.css, web/src/title/FoundActions.tsx, web/src/ui/Window.tsx … ще 7
- 1d743b7 `test`: web/tests/browser/waitlist-actions.spec.ts, web/tests/browser/waitlist-conditions.spec.ts, web/tests/browser/waitlist-groups.spec.ts
- 973e19e `docs`: docs/waitlist.md, docs/web.md
- bfd11df `test`: app/tests/acceptance/features/board_waitlist.feature, app/tests/acceptance/test_board_waitlist.py
- 6bcea8b `feat`: app/infrastructure/http/board_waitlist.py
- 957092a `test`: app/tests/acceptance/features/board_waitlist.feature
- 946bc26 `docs`: docs/waitlist.md, docs/web.md

## Виправлення за рев'ю
—

## git show
```
git show 4365bcd
git show e40a5f0
git show 1d743b7
git show 973e19e
git show bfd11df
git show 6bcea8b
git show 957092a
git show 946bc26
```
