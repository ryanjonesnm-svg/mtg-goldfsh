"""Archidekt: its public JSON API."""

from __future__ import annotations

import json
import re

from goldfish.deck.importers.http import (
    Fetcher,
    Imported,
    ImportFailed,
    canonical_url,
    fetch_page,
)

ARCHIDEKT_RE = re.compile(r"archidekt\.com/(?:api/)?decks/(?P<id>\d+)", re.IGNORECASE)


def parse_archidekt(data: dict, url: str = "") -> Imported:
    if not isinstance(data, dict) or "cards" not in data:
        raise ImportFailed("Archidekt's reply did not contain a card list; the API may have changed. Paste the deck instead.")
    included = {c.get("name"): bool(c.get("includedInDeck", True)) for c in data.get("categories") or []}
    commanders, main, excluded = [], [], []
    notes = []
    for entry in data["cards"]:
        try:
            name = entry["card"]["oracleCard"]["name"]
        except (KeyError, TypeError):
            raise ImportFailed("an Archidekt card entry had no oracle name; the API may have changed. Paste the deck instead.") from None
        qty = int(entry.get("quantity") or 0)
        if qty <= 0:
            continue
        cats = [c for c in entry.get("categories") or [] if c]
        # A card is out of the deck when any of its categories is marked "not in
        # deck" (Maybeboard, Sideboard, ...). On real decks this agrees with
        # deciding by the first category; see DECISIONS.md section 6.
        if any(not included.get(c, True) for c in cats):
            excluded.append((qty, name))
        elif entry.get("companion"):
            excluded.append((qty, name))
            notes.append(f"{name} is marked as companion, so it is outside the 100")
        elif any(c.lower() == "commander" for c in cats):
            commanders.append((qty, name))
        else:
            main.append((qty, name))
    deck_id = data.get("id")
    return Imported(
        site="Archidekt",
        url=url or (f"https://archidekt.com/decks/{deck_id}" if deck_id else ""),
        name=str(data.get("name") or f"Archidekt deck {deck_id}"),
        text=canonical_url(commanders, main, excluded),
        commanders=[n for _, n in commanders],
        notes=notes,
    )


def import_archidekt(url: str, fetch: Fetcher) -> Imported:
    m = ARCHIDEKT_RE.search(url)
    raw = fetch_page(fetch, f"https://archidekt.com/api/decks/{m['id']}/", "Archidekt")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ImportFailed("Archidekt's reply was not JSON; the API may have changed. Paste the deck instead.") from exc
    return parse_archidekt(data, url)
