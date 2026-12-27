---
key: SL-178
title: "Одна версія на ТВ для скачаних файлів"
areas: [app, docs, web]
tests: 16
red: 16a659e
pr: https://github.com/vshfrost/slate/pull/427
---

## Done when
- [ ] є стрім, скачування того самого фільму чи сезону завершено → у Jellyfin лише скачана версія (тест)
- [ ] скачування ще триває або не вдалося → стрім працює (тест)
- [ ] є скачаний файл, людина додає стрім → після успішного додавання скачану версію прибрано разом з файлами (тест)
- [ ] є скачаний файл, завершено інше скачування → лишається нове (тест)
- [ ] збережений без торента файл → замінюється за тими самими правилами (тест)
- [ ] ручна заміна, що видалить скачаний файл → борда й Telegram попереджають і просять підтвердити (тест)
- [ ] нову версію не вдалося додати чи прочитати → старий файл на місці (тест)
- [ ] файл зараз дивляться → видалення відкладається (тест)
- [ ] інші сезони й чужі торенти поза категорією slate не змінюються (тест)
- [ ] сезон скачано частково чи файл спільний для кількох сезонів → чужі серії не видаляються (тест)
- [ ] `docs/download.md` описує правило

**Перевірка**
- [ ] CI на GitHub зелений; локально повний набір не запускаємо

## Назви тестів
- test_vydalyaye_fayl_torenta_v_movies
- test_vydalyaye_teku_torenta_v_shows_razom_z_vmistom
- test_shlyakhu_vzhe_nema_ne_pomylka
- test_poza_movies_i_shows_vidmova_i_fayly_tsili
- test_strm_biblioteky_entries_viddaye_shlyakhy_lyshe_tsoho_torenta
- test_strm_biblioteky_remove_entries_prybyraye_lyshe_nazvani_i_porozhni_teky
- test_film_u_skachanomu_odyn_klyuch_za_bud_yakoyu_nazvoyu_faylu
- test_film_bez_videofayliv_klyuchiv_ne_maye
- test_serial_u_skachanomu_daye_sezon_i_seriyu_kozhnoho_faylu
- test_sempl_treyler_i_fayl_bez_nomera_seriyi_ne_rakhuyutsya
- test_seriya_bez_sezonu_v_nazvi_bere_sezon_z_nazvy_rozdachi
- test_strm_filmu_daye_klyuch_filmu
- test_strm_seriyi_daye_sezon_iz_teky_i_seriyu_z_nazvy
- test_strm_bez_rozpiznanoho_nomera_klyucha_ne_daye
- стрім видалить скачане — рядок питає, «Замінити» шле запит із підтвердженням заміни
- «Скасувати» під питанням про заміну повертає кнопку «Стрімити» без нового запиту

## Файли за шарами
- Тести: app/tests/acceptance/features/board_search_replace.feature, app/tests/acceptance/features/one_version_confirm.feature, app/tests/acceptance/features/one_version_download.feature, app/tests/acceptance/features/one_version_failures.feature, app/tests/acceptance/features/one_version_holds.feature, app/tests/acceptance/features/one_version_unmatched.feature, app/tests/acceptance/test_board_search.py, app/tests/acceptance/test_one_version_folders.py, app/tests/acceptance/test_search.py, app/tests/unit/domain/releases/test_versions.py, web/tests/browser/search.spec.ts
- Код: app/application/board/remove.py, app/application/chat/use_cases.py, app/application/download/remove.py, app/application/download/watch.py, app/application/one_version.py, app/application/ports/library.py, app/application/ports/viewing.py, app/application/search/clicks.py, app/application/search/desk.py, app/application/stream/jobs.py, app/application/stream/replies.py, app/application/stream/run.py … ще 16
- Документація: docs/download.md, docs/stream.md

## Коміти й файли (по порядку)
- 16a659e `test`: app/application/download/remove.py, app/application/download/watch.py, app/application/one_version.py, app/application/ports/library.py, app/application/ports/viewing.py, app/application/search/clicks.py, app/application/stream/run.py, app/domain/identity/access.py … ще 10
- e39e459 `test`: app/tests/acceptance/features/board_search_replace.feature, app/tests/acceptance/features/one_version_confirm.feature, app/tests/acceptance/test_board_search.py, app/tests/acceptance/test_search.py
- 6f5325c `test`: app/tests/acceptance/features/one_version_failures.feature, app/tests/acceptance/test_search.py
- fecd387 `feat`: app/application/chat/use_cases.py, app/application/download/remove.py, app/application/one_version.py, app/application/search/desk.py, app/domain/releases/library.py, app/domain/releases/versions.py, app/infrastructure/db/migrations/versions/0034_kept_path.py, app/infrastructure/db/viewing/repository.py … ще 4
- 8a1ffb4 `feat`: app/application/board/remove.py, app/application/download/remove.py, app/application/download/watch.py, app/application/one_version.py, app/application/stream/jobs.py, app/application/stream/run.py, app/bootstrap/container.py, app/bootstrap/worker.py
- 8e730c2 `feat`: app/application/search/clicks.py, app/application/search/desk.py, app/application/stream/replies.py, web/src/search/Results.tsx, web/src/search/RowItem.tsx, web/src/search/api.ts
- 12a2a53 `docs`: docs/download.md, docs/stream.md
- 9d9592a `test`: app/tests/acceptance/features/one_version_confirm.feature, app/tests/acceptance/features/one_version_download.feature, app/tests/acceptance/features/one_version_failures.feature
- 4c2f669 `test`: app/tests/acceptance/features/one_version_holds.feature, app/tests/acceptance/test_search.py
- b6847f6 `test`: app/tests/acceptance/features/board_search_replace.feature, web/tests/browser/search.spec.ts
- 78a76d3: docs/web-board/README.md
- bdd52d2 `fix`: app/application/one_version.py
… ще 5

## Виправлення за рев'ю
- bdd52d2 fix: one_version не імпортує pathlib у шарі application (SL-178)
- 2e7da21 fix: питання про заміну шукає той самий твір, що чистить заміна, і питає, коли qBittorrent мовчить (SL-178)

## git show
```
git show 16a659e
git show e39e459
git show 6f5325c
git show fecd387
git show 8a1ffb4
git show 8e730c2
git show 12a2a53
git show 9d9592a
git show 4c2f669
git show b6847f6
git show 78a76d3
git show bdd52d2
… ще 5
```
