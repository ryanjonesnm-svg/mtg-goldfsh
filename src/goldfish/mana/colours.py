"""Colours as bit masks: a source that makes "W or U" is W | U."""

from __future__ import annotations

W, U, B, R, G, C = 1, 2, 4, 8, 16, 32
WUBRG = W | U | B | R | G
LETTER_BIT = {"W": W, "U": U, "B": B, "R": R, "G": G, "C": C}
ORDER = "WUBRGC"
COLOUR_BITS = (W, U, B, R, G)


def mask_of(letters) -> int:
    m = 0
    for ch in letters:
        m |= LETTER_BIT[ch.upper()]
    return m


def letters_of(mask: int) -> str:
    return "".join(ch for ch in ORDER if mask & LETTER_BIT[ch])


def bits_of(mask: int) -> list[int]:
    return [b for b in (W, U, B, R, G, C) if mask & b]
