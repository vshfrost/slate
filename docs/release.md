# Реліз

## Випустити

1. Онови `main` і постав тег `vX.Y.Z` (кандидат — `vX.Y.Z-rcN`; інші форми збірка відхиляє):
   `git tag v0.1.0-rc1 origin/main && git push origin v0.1.0-rc1`
2. Workflow `Release` (`.github/workflows/release.yml`) проганяє весь CI. Впав — релізу немає.
3. Далі він збирає архів, перевіряє його й створює GitHub Release з `slate-server-<версія>-linux-amd64.tar.gz` і
   `SHA256SUMS`. Тег з `-rc` дає pre-release, а версію записано як `0.1.0rc1`.

Версія береться лише з тегу; `version = "0.0.0"` в `app/pyproject.toml` не міняй.

## Поставити з релізу

Потрібен Linux amd64 (перевіряється на Debian 13). Мережа потрібна лише щоб завантажити два файли.

```bash
sha256sum -c SHA256SUMS
tar -xzf slate-server-<версія>-linux-amd64.tar.gz
cd slate-server-<версія>-linux-amd64
sudo ./install.sh
slate --version
```

- Версія стає в `/opt/slate/releases/<версія>`, `/opt/slate/current` і `/usr/local/bin/slate` вказують на неї.
- Повторний запуск тієї самої версії її не перебудовує; старі версії лишаються.
- PostgreSQL, ffmpeg, інші сервіси й systemd-юніти `install.sh` не ставить.

## Зібрати й перевірити локально

Linux x86_64, curl, Docker і мережа (GitHub, PyPI):

```bash
infra/release/bundle.sh 0.1.0
infra/release/check-bundle.sh dist/slate-server-0.1.0-linux-amd64.tar.gz
infra/release/check-install.sh dist/slate-server-0.1.0-linux-amd64.tar.gz
```

В архіві: wheel slate і wheelhouse залежностей за `uv.lock`, `requirements.txt` з хешами, Python (у Debian 13 лише 3.13),
статичний `uv`, `install.sh`, `VERSION`, `LICENSE` (якщо є в репо). Версії `uv` і Python задано в `infra/release/bundle.sh`:
Python міняй разом з `infra/docker/app.Dockerfile`.
