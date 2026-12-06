"""What a spell does when it resolves, or a permanent when it enters, toward
winning (Tier 2): damage and life loss, life gain, poison and proliferate,
milling, "loses the game" and "you win the game", tokens, counters and pumps.
The vocabulary is goldfish.cards.effect_text; draws, searches, Treasure and
rituals on resolving are goldfish.cards.effects."""

from __future__ import annotations

import re

from goldfish.cards.effect_model import Effect
from goldfish.cards.effect_text import read_effects
from goldfish.cards.effects import (
    DISCARD_RE,
    DRAW_RE,
    EXTRA_LAND_RE,
    LAND_FROM_HAND_RE,
    REMOVAL_RES,
    SEARCH_RE,
    TO_TOP_RE,
    TREASURE_RE,
)
from goldfish.cards.text import line_context

READ_ELSEWHERE = (SEARCH_RE, DRAW_RE, DISCARD_RE, TO_TOP_RE, TREASURE_RE, EXTRA_LAND_RE, LAND_FROM_HAND_RE, *REMOVAL_RES,
                  re.compile(r"^(?:then )?shuffle|\badd \{|^exile cardname|^storm$|^this spell costs"))
OWN_ENTRY = re.compile(r"^when(?:ever)? cardname enters(?: the battlefield)?(?: or attacks)?, ")


def read_kill_effects(lines: list[str], is_spell: bool, x_ok: bool, notes: list[str]) -> tuple[list[Effect], set[int]]:
    """Returns (effects, used line indices). x_ok: the card has X in its cost."""
    effects: list[Effect] = []
    used: set[int] = set()
    modal = any(re.match(r"^choose (?:one|two|three|one or both|one or more|any number)", ln) for ln in lines)
    for i, line in enumerate(lines):
        ctx = line_context(line, is_spell)
        if ctx not in ("spell", "etb"):
            continue
        text = OWN_ENTRY.sub("", line) if ctx == "etb" else line
        reading = read_effects(text.lstrip("• "), resolving=True, x_ok=x_ok, line=line)
        notes.extend(reading.notes)
        if reading.effects:
            used.add(i)
            effects.extend(reading.effects)
            # The line counts as read, so say which of its sentences were not
            # (draws, searches and the like are read by goldfish.cards.effects).
            notes.extend(f"part of it not modelled: '{s[:60]}'" for s in reading.unread
                         if not any(rx.search(s) for rx in READ_ELSEWHERE))
    if modal and len(used) > 1:
        notes.append("modal: every mode read here is applied, not only the ones chosen")
    return effects, used
