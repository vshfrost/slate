#!/usr/bin/env bash
# Ставить архів у чистому Debian 13, виконує `slate install --slate-only` двічі й перевіряє юніти через `systemd-analyze verify`.
# systemd у контейнері не працює: `systemctl` підмінено заглушкою, що пише виклики в журнал. Потрібен Docker і мережа
# (пакет systemd).
#   infra/release/check-units.sh dist/slate-server-<версія>-linux-amd64.tar.gz
set -euo pipefail
archive="$(realpath "$1")"
name="$(basename "$archive" .tar.gz)"

image=docker.io/library/debian:13-slim
docker pull -q "$image" >/dev/null

# --pids-limit: rootless Podman без нього може дати контейнеру один процес.
docker run --rm -i --pids-limit 1024 -v "$archive:/release.tar.gz:ro" "$image" sh -eu -s "$name" <<'SCRIPT'
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null
apt-get install -y -qq --no-install-recommends systemd >/dev/null
tar -xzf /release.tar.gz -C /root
"/root/$1/install.sh" >/dev/null

printf '#!/bin/sh\necho "$*" >> /tmp/systemctl.log\n' > /usr/local/bin/systemctl
chmod +x /usr/local/bin/systemctl

fail() { echo "$*" >&2; exit 1; }

slate install --slate-only --channel telegram >/dev/null
id slate >/dev/null
[ "$(stat -c %a /etc/slate/slate.env)" = 600 ] || fail "slate.env: права не 0600"
grep -qx 'SLATE_CHAT_CHANNEL=telegram' /etc/slate/slate.env || fail "slate.env без каналу telegram"
grep -qx 'enable slate-api.service slate-worker.service slate-telegram.service slate-address.timer slate-torrserver-watch.timer' /tmp/systemctl.log || fail "telegram не ввімкнено"

# Повторний запуск без каналу: канал з slate.env; файл налаштувань і користувач ті самі.
echo 'SLATE_DATABASE_URL=postgresql+psycopg://slate@db/slate' >> /etc/slate/slate.env
before=$(cksum < /etc/slate/slate.env)
slate install --slate-only >/dev/null
[ "$before" = "$(cksum < /etc/slate/slate.env)" ] || fail "повторний запуск змінив slate.env"
[ "$(getent passwd slate | wc -l)" = 1 ] || fail "користувач slate задубльовано"
[ "$(tail -n 3 /tmp/systemctl.log | grep -c 'enable slate-api.service slate-worker.service slate-telegram.service slate-address.timer slate-torrserver-watch.timer')" = 1 ] || fail "повторний запуск не зберіг канал telegram"
[ "$(ls /etc/systemd/system/slate-*.service | wc -l)" = 6 ] || fail "очікувано шість сервісних юнітів"
[ -f /etc/systemd/system/slate-address.timer ] || fail "нема таймера адреси"
[ -f /etc/systemd/system/slate-torrserver-watch.timer ] || fail "нема таймера перевірки TorrServer"

systemd-analyze verify /etc/systemd/system/slate-*.service /etc/systemd/system/slate-address.timer /etc/systemd/system/slate-torrserver-watch.timer
SCRIPT
echo "архів $name: slate install і юніти гаразд"
