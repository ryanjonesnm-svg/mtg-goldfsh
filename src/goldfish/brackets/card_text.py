"""Mass land denial and extra turns, found by card text."""

from __future__ import annotations

import re

from goldfish.cards.model import CardModel

_COUNT = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_BASICS = r"(?:plains|islands|swamps|mountains|forests)"

# "All permanents" or "all lands" narrowed to some of them is not mass land denial:
# "of the chosen type", "with mana value ...", "named ...", "you control" (your own),
# "target player controls" (one player; Wizards' line is per player).
_NOT_ALL = r"(?!\s+(?:of|with|named|that|you control|target (?:player|opponent) controls))"

# (pattern, reason). Text is lower cased, reminder text removed, one sentence at
# a time. A sentence that spares lands ("except for ... lands") never counts.
MLD_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(?:destroy|exile)s? all\b[^.]*?\blands\b" + _NOT_ALL), "destroys or exiles all lands"),
    (re.compile(r"\b(?:destroy|exile)s? all (?:other )?permanents\b" + _NOT_ALL), "destroys or exiles all permanents, lands included"),
    (re.compile(r"\breturns? all (?:other )?(?:lands|permanents)\b" + _NOT_ALL + r".*\bhands?\b"), "returns all lands to hand"),
    (re.compile(r"\beach (?:player|opponent)\b.*\bsacrifices (x|all|\w+) lands\b"), "makes each player sacrifice lands"),
    (re.compile(r"\beach (?:player|opponent)\b.*\bsacrifices (?:a third|half) of the lands\b"), "makes each player sacrifice lands"),
    (re.compile(r"\blands?\b.*\bthen sacrifices (?:the rest|all other)\b"), "makes each player sacrifice most of their lands"),
    (re.compile(r"\bplayers can't untap more than (?:one|two|three) (?:lands?|permanents?)\b"), "keeps lands tapped"),
    (re.compile(r"\bplayers skip their untap steps?\b"), "keeps lands tapped"),
    (re.compile(r"\b(?:nonbasic )?(?:lands|" + _BASICS + r") don't untap during their controllers' untap steps?\b"), "keeps lands tapped"),
    (re.compile(r"\bopponent taps a land for mana, that land doesn't untap\b"), "keeps lands tapped"),
    (re.compile(r"\bnonbasic lands are " + _BASICS + r"\b"), "changes what nonbasic lands produce"),
    (re.compile(r"\ball " + _BASICS + r" are " + _BASICS + r"\b"), "changes what lands produce"),
    (re.compile(r"\bif a land is tapped for mana, it produces\b"), "changes what lands produce"),
]
EXTRA_TURN_RE = re.compile(r"\btakes? (?:an|one|two|three|x) extra turns?\b")
_SPARES_LANDS = re.compile(r"\bexcept\b[^.]*\blands\b")


def _sentences(text: str) -> list[str]:
    text = re.sub(r"\([^)]*\)", "", text.lower())
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", text) if s.strip()]


def mass_land_denial(card: CardModel) -> str | None:
    """Wizards' mass land denial, by card text: the reason, or None."""
    for sentence in _sentences(card.full_text or card.oracle):
        if _SPARES_LANDS.search(sentence):
            continue
        for pattern, why in MLD_PATTERNS:
            m = pattern.search(sentence)
            if not m:
                continue
            if why == "makes each player sacrifice lands" and m.groups():
                n = m.group(1)
                if n not in ("x", "all") and _COUNT.get(n, int(n) if n.isdigit() else 0) < 4:
                    continue  # Wizards' line is four or more lands per player
            return why
    return None


def extra_turns(card: CardModel) -> bool:
    return any(EXTRA_TURN_RE.search(s) for s in _sentences(card.full_text or card.oracle))
