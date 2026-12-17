---
key: SL-15
title: "авторемукс скачаного"
areas: [app, docs, e2e, infra]
tests: 11
red: c89b3c6
pr: https://github.com/vshfrost/slate/pull/37
---

## Done when
- [ ] Скачано 100% → задача аналізу; погане переплетення чи moov у кінці → ремукс ffmpeg у тимчасовий файл і атомарна заміна — тест на підробленому ffmpeg
- [ ] Не ремуксить файл, який зараз дивляться в Jellyfin (відкладає) — тест
- [ ] DV P7 → P8.1 лише при увімкненому налаштуванні — тест
- [ ] Кроки «аналіз → ремукс → готово» в `/downloads`; збій → повідомлення з причиною — тест
- [ ] Одночасно лише один ремукс — тест

## Назви тестів
- test_bad_interleave_or_moov_at_end_means_slow
- test_analysis_keeps_duration_and_frame_rate
- test_samples_next_to_the_film_are_ignored
- test_several_full_videos_are_left_alone
- test_torrent_without_video_has_nothing_to_remux
- test_plan
- test_remux_needs_the_file_size_and_five_gigabytes
- test_dolby_vision_needs_two_copies
- test_result_is_accepted_only_when_nothing_is_lost
- test_plain_remux_must_keep_dolby_vision
- скачаний mp4 з moov у кінці ремукситься на місці: торент зупинено, людині сказано

## Файли за шарами
- Тести: app/tests/acceptance/features/remux_dv.feature, app/tests/acceptance/features/remux_lock.feature, app/tests/acceptance/features/remux_run.feature, app/tests/acceptance/test_remux.py, app/tests/support/library.py, app/tests/support/remux.py, app/tests/support/torrents.py, app/tests/unit/domain/releases/test_remux.py, e2e/tests/download.spec.ts
- Код: app/application/download/add.py, app/application/download/progress.py, app/application/download/replies.py, app/application/download/watch.py, app/application/ports/library.py, app/application/ports/remux.py, app/application/ports/torrents.py, app/application/remux/__init__.py, app/application/remux/replies.py, app/application/remux/run.py, app/bootstrap/container.py, app/bootstrap/settings.py … ще 24
- Конфіг: infra/compose.yaml
- Документація: docs/README.md, docs/architecture.md, docs/download.md, docs/remux.md

## Виправлення за рев'ю
—

## git show
```
git show c89b3c6
git show ee026a9
git show 51d9743
git show 2d48119
git show 42434ff
git show cf2fa70
```
