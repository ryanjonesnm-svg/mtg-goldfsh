"""Decklists, decks, legality and importing from deck sites.

    decklist.py   parsing pasted decklist text
    build.py      build_deck(): a deck from a decklist and the card index
    model.py      the deck and its warnings
    legality.py   Commander deck rules (warned about, not enforced)
    importers/    fetching decks from deck building sites"""

from goldfish.deck.build import build_deck, load_deck_file
from goldfish.deck.model import Deck, Warning_

__all__ = ["Deck", "Warning_", "build_deck", "load_deck_file"]
