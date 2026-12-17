---
key: SL-8
title: "картка роздачі й перевірка файлу"
areas: [app, docs, e2e, infra]
tests: 13
red: a279d69
pr: https://github.com/vshfrost/slate/pull/28
---

## Done when
- [ ] Кнопка номера → картка: повна назва, роздільність, HDR на екрані, вага, сідери, порада — тест
- [ ] «Перевірити» → задача: роздача тимчасово в TorrServer, ffprobe найбільшого файлу ≤ 60 с, висновок (стрім ок / гальмуватиме / інша роздача / не вдалося) і доріжки; торент, якого не було, прибирається — тест на підроблених TorrServer і ffprobe
- [ ] Профіль Dolby Vision у файлі інший, ніж у назві → рядок про це — тест
- [ ] Автоперевірка ⭐/📀 під час пошуку оновлює їх у повідомленні — тест
- [ ] Роздача вже на стрімі чи скачана → «✅ вже на стрімі / скачано / качається N%» — тест

## Назви тестів
- test_plain_hevc_streams_fine
- test_av1_video_asks_for_another_release
- test_heavy_audio_is_only_a_warning
- test_moov_at_end_slows_the_stream_down
- test_interleave_gap_over_100_mb_slows_the_stream_down
- test_tracks_are_listed_with_language_and_title
- test_dolby_vision_profile_comes_from_the_dovi_record
- test_interleave_gap_is_the_widest_distance_inside_a_window
- test_magnet_hash
- test_owned_label
- test_unknown_hash_is_never_owned
- ⭐ перевіряється сама, картка й «Перевірити» читають файл із TorrServer, тимчасовий торент прибрано
- magnet-роздача перевіряється без збереження в TorrServer; скачане в qBittorrent позначене

## Файли за шарами
- Тести: app/tests/acceptance/features/auto_check.feature, app/tests/acceptance/features/file_check.feature, app/tests/acceptance/features/release_card.feature, app/tests/acceptance/test_chat_access.py, app/tests/acceptance/test_search.py, app/tests/support/torrents.py, app/tests/unit/domain/releases/test_file_check.py, app/tests/unit/domain/releases/test_ownership.py, e2e/tests/check.spec.ts
- Код: app/application/chat/use_cases.py, app/application/ports/probe.py, app/application/ports/searches.py, app/application/ports/torrents.py, app/application/search/check.py, app/application/search/clicks.py, app/application/search/owned.py, app/application/search/replies.py, app/application/search/run.py, app/bootstrap/container.py, app/bootstrap/settings.py, app/bootstrap/worker.py … ще 21
- Конфіг: infra/compose.e2e.yaml, infra/compose.yaml
- Документація: docs/architecture.md, docs/search.md, docs/testing.md

## Виправлення за рев'ю
—

## git show
```
git show a279d69
git show e12e337
git show 54f1492
```
