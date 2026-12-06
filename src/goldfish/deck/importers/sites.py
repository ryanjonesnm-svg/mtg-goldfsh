"""Which sites import from a link and which need a paste, and the dispatcher."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlparse

from goldfish.deck.importers.archidekt import ARCHIDEKT_RE, import_archidekt
from goldfish.deck.importers.deckstats import DECKSTATS_RE, import_deckstats
from goldfish.deck.importers.http import (
    Fetcher,
    Imported,
    ImportFailed,
    PasteNeeded,
    http_get,
)
from goldfish.deck.importers.tappedout import TAPPEDOUT_RE, import_tappedout

GENERIC_STEPS = [
    "Open the deck on the site and find its export or copy option (often labelled Export, Download or Copy).",
    "Choose a plain text format (a list of lines like \"1 Sol Ring\"). MTG Arena and MTGO formats also work.",
    "Paste the text into the box below.",
]

PASTE_SITES = {
    "moxfield.com": (
        "Moxfield",
        "Moxfield has no public API and asks that its site not be read by programs, so the app does not fetch from it. "
        "URL import can be switched on if Moxfield grants permission.",
        [
            "Open the deck on Moxfield.",
            "Use the deck's Export option and copy the deck as text (the Moxfield or plain text format keeps set codes, which is fine).",
            "Paste the text into the box below. If the commander is not marked in the text, pick it from the commander list after loading.",
        ],
    ),
    "mtggoldfish.com": (
        "MTGGoldfish",
        "MTGGoldfish blocks automated downloads behind a browser check.",
        GENERIC_STEPS,
    ),
    "aetherhub.com": ("Aetherhub", "Aetherhub has no public deck export the app can use.", GENERIC_STEPS),
    "edhrec.com": ("EDHREC", "EDHREC pages are built in the browser and have no deck export the app can use.", GENERIC_STEPS),
    "scryfall.com": ("Scryfall", "Scryfall's deck builder export is not wired up yet.", GENERIC_STEPS),
    "mtgtop8.com": ("MTGTop8", "MTGTop8 is not wired up yet.", GENERIC_STEPS),
}


@dataclass(frozen=True)
class Site:
    key: str
    label: str
    pattern: re.Pattern
    handler: Callable[[str, Fetcher], Imported]
    example: str


SITES = [
    Site("archidekt", "Archidekt", ARCHIDEKT_RE, import_archidekt, "https://archidekt.com/decks/123456/my-deck"),
    Site("tappedout", "TappedOut", TAPPEDOUT_RE, import_tappedout, "https://tappedout.net/mtg-decks/my-deck/"),
    Site("deckstats", "Deckstats", DECKSTATS_RE, import_deckstats, "https://deckstats.net/decks/12345/678901-my-deck/en"),
]


def site_table() -> list[dict]:
    rows = [{"site": s.label, "import": "link", "example": s.example, "note": ""} for s in SITES]
    for host, (label, reason, _steps) in PASTE_SITES.items():
        rows.append({"site": label, "import": "paste", "example": f"https://{host}/...", "note": reason})
    rows.append({"site": "Any other site", "import": "paste", "example": "", "note": "paste the deck's text export"})
    return rows


def looks_like_url(text: str) -> bool:
    t = text.strip()
    return bool(re.match(r"^(https?://)?([\w-]+\.)+[a-z]{2,}(/\S*)?$", t, re.IGNORECASE)) and "\n" not in t


def import_url(url: str, fetch: Fetcher | None = None) -> Imported | PasteNeeded:
    """Import a deck from a link. Raises ImportFailed with a reason the user can act on."""
    fetch = fetch or http_get
    url = url.strip()
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = "https://" + url
    for site in SITES:
        if site.pattern.search(url):
            return site.handler(url, fetch)
    host = (urlparse(url).hostname or "").lower()
    for known, (label, reason, steps) in PASTE_SITES.items():
        if host == known or host.endswith("." + known):
            return PasteNeeded(label, url, reason, steps)
    for site in SITES:
        if site.key in host:
            raise ImportFailed(f"that looks like a {site.label} link, but not a deck link. Expected something like {site.example}")
    return PasteNeeded(host or "this site", url, "This site is not one the app can import from.", GENERIC_STEPS)
