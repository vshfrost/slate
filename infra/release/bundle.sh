#!/usr/bin/env bash
# Архів релізу для linux amd64: dist/slate-server-<версія>-linux-amd64.tar.gz і dist/SHA256SUMS.
#   infra/release/bundle.sh <версія або тег>     (1.2.0, v1.2.0, v1.2.0-rc1)
# Потрібні Linux x86_64, curl, Node.js з npm (лише для збірки борди) і доступ до GitHub, PyPI та npm.
# Системний Python не потрібен; на сервері, де стоїть архів, Node теж не потрібен.
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"

[ "$#" -eq 1 ] || { echo "використання: infra/release/bundle.sh <версія>" >&2; exit 2; }
[ "$(uname -sm)" = "Linux x86_64" ] || { echo "архів збирається лише на Linux x86_64" >&2; exit 1; }

# uv зі статичним musl-бінарником: ним збирається архів і він же їде всередині.
uv_version=0.12.23
uv_sha256=1cff8783850e794470aadb73f54b749542a511fc57b0ce6468b64bd3852e0ade
python_version="$(cat "$repo/app/.python-version")"
python_patch=3.14.8 # той самий, що в infra/docker/app.Dockerfile

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

uv_name=uv-x86_64-unknown-linux-musl
curl -fsSL --retry 3 -o "$work/uv.tar.gz" \
  "https://github.com/astral-sh/uv/releases/download/$uv_version/$uv_name.tar.gz"
echo "$uv_sha256  $work/uv.tar.gz" | sha256sum -c --quiet
tar -xzf "$work/uv.tar.gz" -C "$work"
uv="$work/$uv_name/uv"

# Debian 13 має лише Python 3.13, а slate потрібен 3.14 — інтерпретатор їде в архіві.
[ "${python_patch%.*}" = "$python_version" ] || { echo "python_patch не відповідає app/.python-version" >&2; exit 1; }
"$uv" python install --quiet --no-bin --install-dir "$work/pythons" "cpython-$python_patch-linux-x86_64-gnu"
pythons=("$work/pythons/cpython-$python_patch"*-linux-x86_64-gnu)
[ -x "${pythons[0]}/bin/python3" ] || { echo "Python $python_patch не встановився" >&2; exit 1; }

version="$("${pythons[0]}/bin/python3" -I "$repo/app/bootstrap/version.py" "$1")"
name="slate-server-$version-linux-amd64"
out="$work/$name"
mkdir -p "$out/wheelhouse"
cp -a "${pythons[0]}" "$out/python"
cp "$uv" "$out/uv"

# Залежності — строго за uv.lock, з хешами.
"$uv" export --quiet --directory "$repo/app" --locked --no-default-groups --no-emit-project \
  --format requirements-txt --no-header --output-file "$out/requirements.txt"
platforms=()
for glibc in 2_36 2_34 2_28 2_17; do platforms+=(--platform "manylinux_${glibc}_x86_64"); done
platforms+=(--platform manylinux2014_x86_64)
"${pythons[0]}/bin/python3" -I -m pip download --quiet --disable-pip-version-check \
  --require-hashes --only-binary=:all: "${platforms[@]}" \
  --python-version "$python_version" --implementation cp \
  --dest "$out/wheelhouse" --requirement "$out/requirements.txt"

# Версія з тегу записується в копію проєкту: репо не змінюється.
mkdir "$work/src"
for part in pyproject.toml domain application infrastructure bootstrap; do
  cp -a "$repo/app/$part" "$work/src/"
done
# Борда (web/) збирається тут і їде в wheel як bootstrap/board: на сервері Node не потрібен.
npm --prefix "$repo/web" ci --no-audit --no-fund --silent
npm --prefix "$repo/web" run build --silent
[ -f "$repo/web/dist/index.html" ] || { echo "борда не зібралася: нема web/dist/index.html" >&2; exit 1; }
cp -a "$repo/web/dist" "$work/src/bootstrap/board"
find "$work/src" -name __pycache__ -prune -exec rm -rf {} +
sed -i "s/^version = \"0\.0\.0\"$/version = \"$version\"/" "$work/src/pyproject.toml"
grep -qx "version = \"$version\"" "$work/src/pyproject.toml" || { echo "не вдалося задати версію в pyproject.toml" >&2; exit 1; }
"$uv" build --quiet --wheel --python "${pythons[0]}/bin/python3" --out-dir "$out/wheelhouse" "$work/src"
rm -f "$out/wheelhouse/.gitignore"

cp "$repo/infra/release/install.sh" "$out/install.sh"
chmod 755 "$out/install.sh" "$out/uv"
echo "$version" >"$out/VERSION"
if [ -f "$repo/LICENSE" ]; then cp "$repo/LICENSE" "$out/LICENSE"; fi

mkdir -p "$repo/dist"
tar -czf "$repo/dist/$name.tar.gz" --owner=0 --group=0 --numeric-owner -C "$work" "$name"
(cd "$repo/dist" && sha256sum "$name.tar.gz" >SHA256SUMS)
echo "зібрано dist/$name.tar.gz"
