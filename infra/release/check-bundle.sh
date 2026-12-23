#!/usr/bin/env bash
# Перевіряє вміст архіву релізу й SHA256SUMS поруч із ним.
#   infra/release/check-bundle.sh dist/slate-server-<версія>-linux-amd64.tar.gz
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
archive="$(realpath "$1")"
name="$(basename "$archive" .tar.gz)"
version="${name#slate-server-}"
version="${version%-linux-amd64}"

fail() { echo "архів: $*" >&2; exit 1; }

[ "$name" = "slate-server-$version-linux-amd64" ] || fail "неочікувана назва $name"
(cd "$(dirname "$archive")" && sha256sum -c --quiet SHA256SUMS) || fail "SHA256SUMS не збігається"
grep -q "  $name\.tar\.gz$" "$(dirname "$archive")/SHA256SUMS" || fail "архіву нема в SHA256SUMS"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
tar -xzf "$archive" -C "$work"
root="$work/$name"

for file in install.sh uv VERSION requirements.txt python/bin/python3; do
  [ -e "$root/$file" ] || fail "нема $file"
done
[ -x "$root/install.sh" ] || fail "install.sh не виконуваний"
[ "$(cat "$root/VERSION")" = "$version" ] || fail "VERSION не відповідає назві архіву"
[ ! -f "$repo/LICENSE" ] || cmp -s "$repo/LICENSE" "$root/LICENSE" || fail "нема LICENSE"
# Статичний бінарник не має інтерпретатора ELF; ldd каже про це двома способами.
linkage="$(ldd "$root/uv" 2>&1 || true)"
[[ $linkage == *"statically linked"* || $linkage == *"not a dynamic executable"* ]] || fail "uv не статичний"

[ -f "$root/wheelhouse/slate-$version-py3-none-any.whl" ] || fail "нема wheel slate $version"
# Борда зібрана й лежить у wheel: сторінка, скрипт і стилі.
wheel="$root/wheelhouse/slate-$version-py3-none-any.whl"
listing="$("$root/python/bin/python3" -I -c 'import sys, zipfile; print("\n".join(zipfile.ZipFile(sys.argv[1]).namelist()))' "$wheel")"
grep -qx "bootstrap/board/index.html" <<<"$listing" || fail "у wheel нема bootstrap/board/index.html"
grep -Eqx "bootstrap/board/assets/[^/]+\.js" <<<"$listing" || fail "у wheel нема скрипта борди"
grep -Eqx "bootstrap/board/assets/[^/]+\.css" <<<"$listing" || fail "у wheel нема стилів борди"
count=0
while read -r requirement; do
  package="${requirement%%==*}"
  package="${package%%\[*}"
  pinned="${requirement#*==}"
  pinned="${pinned%% *}"
  # Залежності з маркером іншої платформи (Windows) wheel не потребують.
  case "$requirement" in *"sys_platform == 'win32'"* | *"platform_system == 'Windows'"*) continue ;; esac
  found=("$root/wheelhouse/${package//-/_}-$pinned-"*.whl)
  [ -f "${found[0]}" ] || fail "нема wheel для $package==$pinned"
  count=$((count + 1))
done < <(grep -E '^[A-Za-z0-9]' "$root/requirements.txt" | sed 's/ *\\$//')
[ "$count" -gt 0 ] || fail "requirements.txt порожній"

echo "архів $name: вміст гаразд ($count залежностей)"
