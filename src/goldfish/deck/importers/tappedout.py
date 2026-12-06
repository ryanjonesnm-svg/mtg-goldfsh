"""TappedOut: its public embed widget."""

from __future__ import annotations

import html
import json
import re

from goldfish.deck.importers.http import (
    Fetcher,
    Imported,
    ImportFailed,
    canonical_url,
    fetch_page,
)

TAPPEDOUT_RE = re.compile(r"tappedout\.net/mtg-decks/(?P<slug>[\w-]+)", re.IGNORECASE)
_TO_TOKEN = re.compile(
    r"<h3[^>]*>(?P<heading>.*?)</h3>|<li[^>]*class=\"tappedout-member\"[^>]*>(?P<item>.*?)</li>", re.IGNORECASE | re.DOTALL
)
_TAG = re.compile(r"<[^>]+>")


def parse_tappedout(data: dict, url: str = "") -> Imported:
    board = data.get("board") if isinstance(data, dict) else None
    if not board:
        raise ImportFailed("TappedOut's reply had no deck board; the deck may be private or the widget may have changed. Paste the deck instead.")
    commanders, main, excluded = [], [], []
    section = "deck"
    for m in _TO_TOKEN.finditer(board):
        if m["heading"] is not None:
            heading = html.unescape(_TAG.sub("", m["heading"])).strip().lower()
            if heading.startswith("commander"):
                section = "commander"
            elif any(w in heading for w in ("sideboard", "maybe", "acquire")):
                section = "excluded"
            else:
                section = "deck"
            continue
        item = m["item"]
        qm = re.search(r"(\d+)\s*x", _TAG.sub(" ", item))
        nm = re.search(r"<a[^>]*>(.*?)</a>", item, re.DOTALL)
        if not nm:
            continue
        qty = int(qm.group(1)) if qm else 1
        name = html.unescape(_TAG.sub("", nm.group(1))).strip()
        {"commander": commanders, "deck": main, "excluded": excluded}[section].append((qty, name))
    if not (commanders or main):
        raise ImportFailed("no cards found in TappedOut's reply; the widget format may have changed. Paste the deck instead.")
    return Imported(
        site="TappedOut",
        url=url or str(data.get("url") or ""),
        name=html.unescape(str(data.get("title") or "TappedOut deck")),
        text=canonical_url(commanders, main, excluded),
        commanders=[n for _, n in commanders],
        notes=["TappedOut's embed widget lists the main deck and commander only; any sideboard or maybeboard is not included"],
    )


def import_tappedout(url: str, fetch: Fetcher) -> Imported:
    m = TAPPEDOUT_RE.search(url)
    raw = fetch_page(fetch, f"https://tappedout.net/api/deck/widget/?deck={m['slug']}", "TappedOut")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ImportFailed("TappedOut's reply was not JSON; the widget may have changed. Paste the deck instead.") from exc
    return parse_tappedout(data, url)
