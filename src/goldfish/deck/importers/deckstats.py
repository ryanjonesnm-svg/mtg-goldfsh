"""Deckstats: the deck page's text export."""

from __future__ import annotations

import re

from goldfish.deck.decklist import parse_line
from goldfish.deck.importers.http import (
    Fetcher,
    Imported,
    ImportFailed,
    canonical_url,
    fetch_page,
)

DECKSTATS_RE = re.compile(r"deckstats\.net/decks/(?P<user>\d+)/(?P<deck>\d+)(?P<slug>-[^/?#]*)?", re.IGNORECASE)


def parse_deckstats(text: str, url: str = "", name: str = "Deckstats deck") -> Imported:
    """Deckstats' export: plain headings ("Commander", "Lands", "Sideboard", or a
    custom name) and card lines that always start with a quantity."""
    if "<html" in text[:500].lower():
        raise ImportFailed("Deckstats sent a web page instead of the deck export; the deck may be private. Paste the deck instead.")
    commanders, main, excluded = [], [], []
    section = "deck"
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        if not line[0].isdigit() and not line.upper().startswith("SB:"):
            low = line.lower().rstrip(":")
            if low.startswith("commander"):
                section = "commander"
            elif any(w in low for w in ("sideboard", "maybeboard", "maybe", "considering", "tokens")):
                section = "excluded"
            else:
                section = "deck"
            continue
        parsed = parse_line(line, 0, "sideboard" if section == "excluded" else None)
        if parsed is None:
            continue
        if parsed.excluded or section == "excluded":
            excluded.append((parsed.qty, parsed.name))
        elif section == "commander" or parsed.is_commander:
            commanders.append((parsed.qty, parsed.name))
        else:
            main.append((parsed.qty, parsed.name))
    if not (commanders or main):
        raise ImportFailed("no cards found in the Deckstats export; the deck may be private or empty. Paste the deck instead.")
    return Imported(
        site="Deckstats",
        url=url,
        name=name,
        text=canonical_url(commanders, main, excluded),
        commanders=[n for _, n in commanders],
    )


def import_deckstats(url: str, fetch: Fetcher) -> Imported:
    m = DECKSTATS_RE.search(url)
    slug = m["slug"] or ""
    raw = fetch_page(fetch, f"https://deckstats.net/decks/{m['user']}/{m['deck']}{slug}/en?export_txt=1", "Deckstats")
    name = slug.lstrip("-").replace("-", " ").strip() or f"Deckstats deck {m['deck']}"
    return parse_deckstats(raw.decode("utf-8", "replace"), url, name)
