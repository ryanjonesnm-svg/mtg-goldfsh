"""What a spell does when it resolves, or a permanent when it enters (Tier
2), in the effect vocabulary of goldfish.cards.effect_text: winning (damage
and life loss, poison, milling, losing the game), building (tokens, counters,
pumps) and card flow (draws, discards, wheels, Treasure). Searches, rituals
and extra land drops are goldfish.cards.effects."""

from __future__ import annotations

import re

from goldfish.cards.effect_model import Effect
from goldfish.cards.effect_text import read_effects
from goldfish.cards.effects import EXTRA_LAND_RE, LAND_FROM_HAND_RE, REMOVAL_RES
from goldfish.cards.opponent_only import unread_note
from goldfish.cards.search import SEARCH_RE
from goldfish.cards.text import line_context

READ_ELSEWHERE = (SEARCH_RE, EXTRA_LAND_RE, LAND_FROM_HAND_RE, *REMOVAL_RES,
                  re.compile(r"^(?:then )?shuffle|\badd \{|^exile cardname|^storm$|^this spell costs"))
OWN_ENTRY = re.compile(r"^when(?:ever)? cardname enters(?: the battlefield)?(?: or attacks)?"
                       r"(?P<also> or is put into a graveyard from the battlefield| or dies| and whenever [^,]+)?, ")


def read_kill_effects(lines: list[str], is_spell: bool, x_ok: bool, notes: list[str]) -> tuple[list[Effect], set[int]]:
    """Returns (effects, used line indices). x_ok: the card has X in its cost."""
    effects: list[Effect] = []
    used: set[int] = set()
    for i, line in enumerate(lines):
        ctx = line_context(line, is_spell)
        if ctx not in ("spell", "etb") or line.startswith("as an additional cost"):
            continue  # an additional cost is read with the card's costs
        text = line
        if ctx == "etb" and (own := OWN_ENTRY.match(line)):
            text = line[own.end():]
            also = own["also"] or ""
            if also and not also.startswith(" and whenever"):  # "and whenever ..." is read as a trigger
                notes.append(f"only its entering is modelled, not when it {also.removeprefix(' or ')[:50]}")
        reading = read_effects(text.lstrip("• "), resolving=True, x_ok=x_ok, line=line)
        notes.extend(reading.notes)
        if reading.effects:
            used.add(i)
            effects.extend(reading.effects)
            # The line counts as read, so say which of its sentences were not
            # (draws, searches and the like are read by goldfish.cards.effects).
            notes.extend(unread_note(s) for s in reading.unread
                         if not any(rx.search(s) for rx in READ_ELSEWHERE))
    return effects, used
