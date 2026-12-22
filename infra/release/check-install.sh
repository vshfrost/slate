#!/usr/bin/env bash
# Ставить архів у чистому Debian 13 без мережі, двічі, і перевіряє `slate --version`. Потрібен Docker.
#   infra/release/check-install.sh dist/slate-server-<версія>-linux-amd64.tar.gz
set -euo pipefail
archive="$(realpath "$1")"
name="$(basename "$archive" .tar.gz)"
version="${name#slate-server-}"
version="${version%-linux-amd64}"

# Образ тягнеться окремо: сам контейнер мережі не має.
image=docker.io/library/debian:13-slim
docker pull -q "$image" >/dev/null

# --pids-limit: rootless Podman без нього може дати контейнеру один процес.
docker run --rm -i --network none --pids-limit 1024 -v "$archive:/release.tar.gz:ro" "$image" \
  sh -eu -s "$name" "$version" <<'SCRIPT'
tar -xzf /release.tar.gz -C /root
cd "/root/$1"
check() {
  got=$(cd / && slate --version)
  [ "$got" = "slate $2" ] || { echo "slate --version: '$got', а не 'slate $2'" >&2; exit 1; }
}
./install.sh
check "$@"
# Застосунок і його залежності імпортуються з установленого venv.
(cd / && /opt/slate/current/venv/bin/python -I -c 'import bootstrap.api, bootstrap.worker, psycopg')
# Борда встановилася разом із кодом; у контейнері нема Node, тож вона готова.
(cd / && /opt/slate/current/venv/bin/python -I -c 'from bootstrap.api import RELEASE_BOARD_DIR as d; assert (d / "index.html").is_file(), d')
before=$(stat -c '%i %Y' "/opt/slate/releases/$2/.installed")
./install.sh
check "$@"
[ "$before" = "$(stat -c '%i %Y' "/opt/slate/releases/$2/.installed")" ] || { echo "повторний запуск перебудував версію" >&2; exit 1; }
# --no-switch ставить версію поруч і не створює посилань.
SLATE_ROOT=/root/beside ./install.sh --no-switch
[ -f "/root/beside/releases/$2/.installed" ] || { echo "--no-switch не поставив версію" >&2; exit 1; }
[ ! -e /root/beside/current ] || { echo "--no-switch створив current" >&2; exit 1; }
SCRIPT
echo "архів $name: встановлення без мережі гаразд"
