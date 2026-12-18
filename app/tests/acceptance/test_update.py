"""Кроки для features/update_find.feature, update_install.feature, update_rollback.feature і update_github.feature."""

import hashlib
import io
import json
import os
from pathlib import Path
from typing import IO

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from application.ports.updates import ReleaseNotFound
from application.update.run import UpdateResult, UpdateSlate
from infrastructure.update.github import GitHubReleases
from infrastructure.update.local import LocalReleases
from tests.support.slate_update import FakeFeed, FakeServices, make_archive

scenarios("features/update_find.feature")
scenarios("features/update_install.feature")
scenarios("features/update_rollback.feature")
scenarios("features/update_github.feature")

REPOSITORY = "vshfrost/slate"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "slate"


@pytest.fixture
def store(root: Path) -> LocalReleases:
    return LocalReleases(root)


@pytest.fixture
def feed(tmp_path: Path) -> FakeFeed:
    (tmp_path / "downloads").mkdir()
    return FakeFeed(tmp_path / "downloads")


@pytest.fixture
def services(store: LocalReleases) -> FakeServices:
    return FakeServices(store)


@pytest.fixture
def outcome() -> list[UpdateResult]:
    return []


def _names(text: str) -> list[str]:
    return text.split(", ")


@given(parsers.parse('стоять версії "{versions}", активна "{active}"'))
def installed_versions(root: Path, versions: str, active: str) -> None:
    for version in _names(versions):
        release = root / "releases" / version
        release.mkdir(parents=True)
        (release / ".installed").touch()
    (root / "current").symlink_to(f"releases/{active}")


@given(parsers.parse('остання версія релізу "{version}"'))
def latest_release(feed: FakeFeed, version: str) -> None:
    feed.latest_version = version
    feed.publish(version)


@given(parsers.parse('остання версія релізу "{version}" з хибною сумою'))
def latest_release_wrong_sum(feed: FakeFeed, version: str) -> None:
    feed.latest_version = version
    feed.publish(version, sha256="0" * 64)


@given(parsers.parse('остання версія релізу "{version}" із зіпсованим архівом'))
def latest_release_broken_archive(feed: FakeFeed, version: str) -> None:
    broken = b"not a tarball"
    feed.latest_version = version
    feed.publish(version, archive=broken, sha256=hashlib.sha256(broken).hexdigest())


@given(parsers.parse('у релізах є версія "{version}"'))
def release_exists(feed: FakeFeed, version: str) -> None:
    feed.publish(version)


@given("міграції нової версії падають")
def migrations_fail(services: FakeServices) -> None:
    services.fail_migration = True


@given(parsers.parse('перезапуск сервісів падає на версії "{version}"'))
def restart_fails(services: FakeServices, version: str) -> None:
    services.fail_restart_on = version


@when("виконують оновлення")
def update(
    feed: FakeFeed,
    store: LocalReleases,
    services: FakeServices,
    outcome: list[UpdateResult],
) -> None:
    outcome.append(UpdateSlate(feed, store, services).execute())


@when(parsers.parse('виконують оновлення до версії "{version}"'))
def update_to(
    feed: FakeFeed,
    store: LocalReleases,
    services: FakeServices,
    outcome: list[UpdateResult],
    version: str,
) -> None:
    outcome.append(UpdateSlate(feed, store, services).execute(version))


@pytest.fixture
def replacements() -> list[tuple[str, str]]:
    return []


@when("виконують оновлення, стежачи за посиланням")
def update_watching_link(
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
    replacements: list[tuple[str, str]],
    feed: FakeFeed,
    store: LocalReleases,
    services: FakeServices,
    outcome: list[UpdateResult],
) -> None:
    real_replace = os.replace
    current = root / "current"

    def watching_replace(source: str | Path, target: str | Path) -> None:
        if Path(target) == current:
            replacements.append((str(current.readlink()), str(Path(source).readlink())))
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", watching_replace)
    outcome.append(UpdateSlate(feed, store, services).execute())


@then(parsers.parse('відповідь "{fragment}"'))
def reply_has(outcome: list[UpdateResult], fragment: str) -> None:
    assert fragment in outcome[0].text


@then(parsers.parse('активна версія "{version}"'))
def active_is(store: LocalReleases, version: str) -> None:
    assert store.active() == version


@then(parsers.parse('стоять версії "{versions}"'))
def versions_are(store: LocalReleases, versions: str) -> None:
    assert store.installed() == _names(versions)


@then(parsers.parse('current — посилання на "{target}"'))
def current_points_to(root: Path, target: str) -> None:
    assert (root / "current").is_symlink()
    assert str((root / "current").readlink()) == target
    assert (root / "current" / ".installed").exists()


@then(
    parsers.parse(
        'посилання замінили одним перейменуванням, поки воно вказувало на "{old}"'
    )
)
def replaced_atomically(replacements: list[tuple[str, str]], old: str) -> None:
    # Одна заміна: до неї `current` ще вказував на стару версію, а тимчасове посилання — уже на нову.
    assert replacements == [(old, "releases/0.3.0")]


@then("тимчасового посилання не лишилося")
def no_temporary_link(root: Path) -> None:
    assert sorted(path.name for path in root.iterdir()) == ["current", "releases"]


@then("нічого не завантажено")
def nothing_downloaded(feed: FakeFeed) -> None:
    assert feed.downloaded == []


@then(parsers.parse('завантажено версії "{versions}"'))
def downloaded(feed: FakeFeed, versions: str) -> None:
    assert feed.downloaded == _names(versions)


@then("сервіси не чіпали")
def services_untouched(services: FakeServices) -> None:
    assert services.calls == []


@then(parsers.parse('сервіси викликали так: "{calls}"'))
def services_called(services: FakeServices, calls: str) -> None:
    assert services.calls == _names(calls)


# GitHub

GITHUB_API = f"https://api.github.com/repos/{REPOSITORY}/releases"


class FakeWeb:
    def __init__(self) -> None:
        self.pages: dict[str, bytes] = {}
        self.opened: list[str] = []

    def __call__(self, url: str) -> IO[bytes]:
        self.opened.append(url)
        if url not in self.pages:
            raise FileNotFoundError(url)
        return io.BytesIO(self.pages[url])


@pytest.fixture
def web() -> FakeWeb:
    return FakeWeb()


@pytest.fixture
def github(web: FakeWeb, tmp_path: Path) -> GitHubReleases:
    (tmp_path / "gh").mkdir()
    return GitHubReleases(REPOSITORY, web, str(tmp_path / "gh"))


def _release_json(tag: str) -> bytes:
    version = tag.removeprefix("v").replace("-rc", "rc")
    name = f"slate-server-{version}-linux-amd64.tar.gz"
    base = f"https://github.com/{REPOSITORY}/releases/download/{tag}"
    assets = [
        {"name": name, "browser_download_url": f"{base}/{name}"},
        {"name": "SHA256SUMS", "browser_download_url": f"{base}/SHA256SUMS"},
    ]
    return json.dumps({"tag_name": tag, "assets": assets}).encode()


@given(parsers.parse('останній реліз на GitHub має тег "{tag}"'))
def github_latest(web: FakeWeb, tag: str) -> None:
    web.pages[f"{GITHUB_API}/latest"] = _release_json(tag)


@given(parsers.parse('реліз "{tag}" на GitHub має архів і SHA256SUMS'))
def github_release(web: FakeWeb, tag: str) -> None:
    version = tag.removeprefix("v")
    name = f"slate-server-{version}-linux-amd64.tar.gz"
    base = f"https://github.com/{REPOSITORY}/releases/download/{tag}"
    archive = make_archive(version)
    web.pages[f"{GITHUB_API}/tags/{tag}"] = _release_json(tag)
    web.pages[f"{base}/{name}"] = archive
    web.pages[f"{base}/SHA256SUMS"] = (
        f"{'a' * 64}  other-file.txt\n{hashlib.sha256(archive).hexdigest()}  {name}\n"
    ).encode()


@given(parsers.parse('на GitHub немає релізу "{tag}"'))
def github_missing(tag: str) -> None:
    return None


@pytest.fixture
def fetched() -> dict[str, object]:
    return {}


@when(parsers.parse('завантажують версію "{version}" з GitHub'))
def github_download(
    github: GitHubReleases, fetched: dict[str, object], version: str
) -> None:
    with github.download(version) as download:
        fetched["sha256"] = download.sha256
        fetched["bytes"] = Path(download.path).read_bytes()


@then(parsers.parse('остання версія за каналом "{version}"'))
def github_latest_is(github: GitHubReleases, version: str) -> None:
    assert github.latest() == version


@then("архів збережено з вмістом релізу")
def github_archive_saved(fetched: dict[str, object]) -> None:
    assert fetched["bytes"] == make_archive("0.3.0")


@then("очікувана сума — з рядка SHA256SUMS для цього архіву")
def github_sum(fetched: dict[str, object]) -> None:
    assert fetched["sha256"] == hashlib.sha256(make_archive("0.3.0")).hexdigest()


@then(parsers.parse('завантаження версії "{version}" з GitHub дає «нема в релізах»'))
def github_not_found(github: GitHubReleases, version: str) -> None:
    with pytest.raises(ReleaseNotFound), github.download(version):
        pass
