"""Static ways a card wins: drawing from an empty library (Laboratory Maniac,
Jace, Wielder of Mysteries). Alternate wins on a trigger or ability ("at the
beginning of your upkeep, if you have 40 or more life, you win the game") are
read as triggers and abilities, with their condition (goldfish.cards.triggers)."""

from __future__ import annotations

import re

DRAW_WIN_RE = re.compile(r"if you would draw a card while your library has no cards in it, you win the game instead")


def read_draw_win(lines: list[str]) -> tuple[bool, set[int]]:
    """Whether the card wins on a draw from an empty library, and the line used."""
    for i, line in enumerate(lines):
        if DRAW_WIN_RE.search(line):
            return True, {i}
    return False, set()
