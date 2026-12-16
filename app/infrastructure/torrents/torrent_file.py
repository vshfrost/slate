"""hash роздачі з .torrent-лінка: завантаження файлу й SHA-1 його словника `info`.

Лінки Prowlarr збережені без apikey — він додається лише для адреси самого Prowlarr. Prowlarr може
відповісти переадресацією на magnet: тоді hash береться з нього. Адреси в помилки не потрапляють.
"""

import hashlib
import http.client
import urllib.error
import urllib.request
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from application.ports.torrents import TorrentSource, TorrentsUnavailable
from domain.releases.ownership import magnet_hash

MAX_TORRENT = 10 * 1024 * 1024
_NOT_TORRENT = "замість .torrent прийшло не те"


def info_hash_of(content: bytes) -> str:
    """SHA-1 байтів значення `info` (BitTorrent v1) — без перекодування."""

    def end(at: int) -> int:
        kind = content[at : at + 1]
        if kind == b"i":
            return content.index(b"e", at) + 1
        if kind in (b"l", b"d"):
            at += 1
            while content[at : at + 1] != b"e":
                at = end(at)
            return at + 1
        colon = content.index(b":", at)
        stop = colon + 1 + int(content[at:colon])
        if stop > len(content) or int(content[at:colon]) < 0:
            raise ValueError(_NOT_TORRENT)
        return stop

    if content[:1] != b"d":
        raise TorrentsUnavailable(_NOT_TORRENT)
    try:
        at = 1
        while content[at : at + 1] != b"e":
            value = end(at)
            stop = end(value)
            if content[at:value] == b"4:info":
                return hashlib.sha1(
                    content[value:stop], usedforsecurity=False
                ).hexdigest()
            at = stop
    except ValueError, RecursionError:
        pass
    raise TorrentsUnavailable(_NOT_TORRENT)


def _with_key(link: str, prowlarr_url: str, api_key: str) -> str:
    parts, prowlarr = urlsplit(link), urlsplit(prowlarr_url)
    if not api_key or (parts.scheme, parts.netloc) != (
        prowlarr.scheme,
        prowlarr.netloc,
    ):
        return link
    query = [*parse_qsl(parts.query, keep_blank_values=True), ("apikey", api_key)]
    return urlunsplit(parts._replace(query=urlencode(query)))


def load_source(
    link: str, *, prowlarr_url: str, api_key: str, timeout: float
) -> TorrentSource:
    """Блокуючий виклик."""
    if link.startswith("magnet:"):
        return _from_magnet(link)
    if urlsplit(link).scheme not in ("http", "https"):
        raise TorrentsUnavailable("лінк роздачі не magnet і не http")
    url = _with_key(link, prowlarr_url, api_key)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 (лише http/https)
            content = response.read(MAX_TORRENT)
    except urllib.error.HTTPError as error:
        location = error.headers.get("Location", "")
        if location.startswith("magnet:"):
            return _from_magnet(location)
        raise TorrentsUnavailable(f".torrent не віддано: HTTP {error.code}") from None
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise TorrentsUnavailable(
            f".torrent не віддано: {type(error).__name__}"
        ) from None
    return TorrentSource(info_hash=info_hash_of(content), link=link, content=content)


def _from_magnet(link: str) -> TorrentSource:
    info_hash = magnet_hash(link)
    if not info_hash:
        raise TorrentsUnavailable("у magnet-лінку нема hash")
    return TorrentSource(info_hash=info_hash, link=link)
