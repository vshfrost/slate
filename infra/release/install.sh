#!/bin/sh
# Ставить slate з розпакованого архіву релізу в /opt/slate. Мережа не потрібна: sudo ./install.sh
# Повторний запуск тієї самої версії безпечний: готова версія не перебудовується.
set -eu
umask 022

[ "$(id -u)" -eq 0 ] || { echo "запусти від root: sudo ./install.sh" >&2; exit 1; }
[ "$(uname -m)" = "x86_64" ] || { echo "підтримується лише amd64" >&2; exit 1; }

src=$(cd "$(dirname "$0")" && pwd)
root=/opt/slate
version=$(cat "$src/VERSION")
case $version in
  "" | *[!0-9a-z.]* | .*) echo "хибний файл VERSION" >&2; exit 1 ;;
esac
target=$root/releases/$version

if [ -f "$target/.installed" ]; then
  echo "slate $version уже встановлено"
else
  # Без позначки .installed тека лишилася від перерваного встановлення — збираємо наново.
  rm -rf "$target"
  mkdir -p "$target"
  cp -R "$src/python" "$target/python"
  "$src/uv" venv --quiet --offline --no-config --python "$target/python/bin/python3" "$target/venv"
  "$src/uv" pip install --quiet --offline --no-config --no-index --find-links "$src/wheelhouse" \
    --compile-bytecode --link-mode copy --python "$target/venv/bin/python" \
    --require-hashes --requirement "$src/requirements.txt"
  "$src/uv" pip install --quiet --offline --no-config --no-index --no-deps \
    --compile-bytecode --link-mode copy --python "$target/venv/bin/python" \
    "$src/wheelhouse/slate-$version-py3-none-any.whl"
  "$target/venv/bin/slate" --version >/dev/null
  touch "$target/.installed"
  echo "slate $version встановлено"
fi

ln -sfn "releases/$version" "$root/current"
mkdir -p /usr/local/bin
ln -sfn "$root/current/venv/bin/slate" /usr/local/bin/slate
