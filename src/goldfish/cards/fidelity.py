"""How much of a card's text the simulator reads: all of it, part of it (a
note says some of its text is not modelled), or none (Tier 1, a generic
N-drop). Notes that record a deliberate simplification (life payments, X
paid as 1, a land type given for its mana only) do not count as unread text."""

from __future__ import annotations

import re

from goldfish.cards.model import CardModel
from goldfish.cards.opponent_only import set_aside
from goldfish.cards.text import is_keyword_line, normalise_text

FULL, PARTIAL, NONE, UNMATCHED = "full", "partial", "none", "unmatched"

UNREAD_RE = re.compile(r"\b(?:ignored|not modelled|not understood|not read|left out|not supported|partly understood|no modelled)\b")
# Simplifications the README lists, which a goldfish makes on purpose.
ASSUMED_RE = re.compile(r"life not modelled|matters little|an opponent does|removal card are not used|removal card is never cast|no effect in a goldfish")


def unread_notes(notes: list[str]) -> list[str]:
    """The notes that say some of the card's text is not modelled."""
    return [n for n in notes if UNREAD_RE.search(n) and not ASSUMED_RE.search(n)]


def text_read(card: CardModel) -> str:
    """FULL, PARTIAL, NONE, or UNMATCHED for a name not found. A Tier 1 card
    with no rules text beyond keywords (a vanilla creature) is read in full."""
    if card.tier == 0:
        return UNMATCHED
    if card.tier == 1:
        lines = set_aside(normalise_text(card.oracle, card.name, card.legendary), [])[0]
        return NONE if any(not is_keyword_line(ln) for ln in lines) else FULL
    return PARTIAL if unread_notes(card.notes) else FULL
