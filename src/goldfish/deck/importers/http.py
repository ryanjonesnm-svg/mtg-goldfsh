"""Fetching deck pages, and the results an importer returns."""

from __future__ import annotations

import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Callable

from goldfish import __version__

USER_AGENT = f"mtg-goldfish/{__version__} (deck import)"
TIMEOUT = 20

Fetcher = Callable[[str], bytes]


class ImportFailed(Exception):
    """The site was recognised but the deck could not be read. The message says why and what to do."""


@dataclass
class Imported:
    site: str
    url: str
    name: str
    text: str
    commanders: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    kind: str = "imported"

    def as_dict(self):
        return asdict(self)


@dataclass
class PasteNeeded:
    site: str
    url: str
    reason: str
    steps: list[str]
    kind: str = "paste"

    def as_dict(self):
        return asdict(self)


def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, text/plain, */*"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read()


def fetch_page(fetch: Fetcher, url: str, site: str) -> bytes:
    try:
        return fetch(url)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise ImportFailed(
                f"{site} refused the request (HTTP {exc.code}). The deck may be private, or the site may be blocking "
                "automated requests right now. Paste the deck's text export instead."
            ) from exc
        if exc.code == 404:
            raise ImportFailed(f"{site} says this deck does not exist (HTTP 404). Check the link, or whether the deck is private.") from exc
        if exc.code == 429:
            raise ImportFailed(f"{site} is rate limiting requests (HTTP 429). Wait a minute and try again, or paste the deck.") from exc
        raise ImportFailed(f"{site} returned HTTP {exc.code}. Paste the deck's text export instead.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise ImportFailed(f"could not reach {site} ({reason}). Check your connection, or paste the deck instead.") from exc


def canonical_url(commanders: list[tuple[int, str]], main: list[tuple[int, str]], excluded: list[tuple[int, str]]) -> str:
    out: list[str] = []
    if commanders:
        out.append("Commander")
        out += [f"{q} {n}" for q, n in commanders]
    out.append("Deck")
    out += [f"{q} {n}" for q, n in main]
    if excluded:
        out.append("Maybeboard")
        out += [f"{q} {n}" for q, n in excluded]
    return "\n".join(out) + "\n"
