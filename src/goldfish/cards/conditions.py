"""Conditions in card text ("if you have 40 or more life") as Condition data.

A condition the engine cannot check reads as None, and the effect it guards
is then not modelled: an effect is never applied without its condition."""

from __future__ import annotations

import re

from goldfish.cards.effect_model import Condition
from goldfish.cards.text import count_word, singular
from goldfish.mana.colours import LETTER_BIT

N = r"(?P<n>\w+)"
COLOUR_LETTER = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}

# (pattern, kind): matched against the whole condition text.
CONDITION_RES = (
    (re.compile(rf"^you control {N} or more (?P<what>[a-z]+(?: or [a-z]+)*?)(?P<distinct> with different names)?$"), "control"),
    (re.compile(rf"^you control {N} or more (?P<what>[a-z]+)s? named cardname$"), "named"),
    (re.compile(rf"^you control a creature with power {N} or greater$"), "creature_power"),
    (re.compile(rf"^you have {N} or more life$"), "life"),
    (re.compile(rf"^you have exactly {N} life$"), "life_exact"),
    (re.compile(r"^your life total is (?:greater than or equal to|at least) your starting life total$"), "life_start"),
    (re.compile(rf"^{N} or more (?P<what>creature )?cards are in your graveyard$"), "graveyard"),
    (re.compile(rf"^there are {N} or more (?P<what>creature )?cards in your graveyard$"), "graveyard"),
    (re.compile(rf"^(?:there are|cardname has|it has) {N} or more (?P<counter>[a-z+/0-9]+) counters on (?:it|cardname)$"), "counters"),
    (re.compile(rf"^you have exactly {N} cards in (?:your )?hand$"), "hand_exact"),
    (re.compile(r"^(?:your library has no cards in it|there are no cards in your library|you have no cards in your library)$"),
     "library_empty"),
    (re.compile(rf"^you have {N} or more cards in your library$"), "library_at_least"),
    (re.compile(rf"^an opponent has {N} or more poison counters$"), "poison"),
    (re.compile(r"^x is greater than or equal to the number of cards in your library$"), "devotion_library"),
    (re.compile(r"^you control no permanents other than cardname and have no cards in hand$"), "barren"),
    (re.compile(rf"^there are {N} colors among permanents you control$"), "colours_among"),
    (re.compile(rf"^there are {N} or more card types among permanents you control and/or cards in your graveyard$"),
     "card_types_among"),
    (re.compile(r"^you control a land of each basic land type and a creature of each color$"), "coalition"),
    (re.compile(r"^cardname is untapped$"), "untapped"),
    (re.compile(r"^you control no (?P<what>[a-z]+(?: or [a-z]+)*)$"), "control_none"),  # Ophiomancer's "no snakes"
    # "you control an artifact", "you control a swamp": one or more
    (re.compile(r"^you control (?P<n>a|an) (?P<what>[a-z]+(?: or (?:an? )?[a-z]+)*)$"), "control"),  # "a swamp or a mountain"
)
# "you control an Urza's Mine and an Urza's Power-Plant": one of each type
# (a possessive before the type is part of its name, which every one shares).
BOTH_RE = re.compile(r"^you control an? (?:[a-z]+'s )?(?P<a>[a-z\-]+) and an? (?:[a-z]+'s )?(?P<b>[a-z\-]+)$")


def read_condition(text: str, line: str = "") -> Condition | None:
    """The condition, or None when it is not one the engine can check. line
    is the whole card line, for what X is (Thassa's Oracle)."""
    text = text.strip().rstrip(".").strip()
    one = _one(text, line)
    if one is not None:
        return one
    if m := BOTH_RE.match(text):
        return Condition("control", 1, frozenset({singular(m["a"])}), also=(Condition("control", 1, frozenset({singular(m["b"])})),))
    parts = [p for p in re.split(r",? and (?=there |your |you )|, (?=there |your |you )", text) if p]
    if len(parts) < 2:
        return None
    read = [_one(p, line) for p in parts]
    if any(c is None for c in read):
        return None
    return Condition(read[0].kind, read[0].n, read[0].what, read[0].distinct, read[0].counter, read[0].colour, tuple(read[1:]))


def _one(text: str, line: str) -> Condition | None:
    for rx, kind in CONDITION_RES:
        m = rx.match(text)
        if not m:
            continue
        groups = m.groupdict()
        n = count_word(groups["n"]) if groups.get("n") else 0
        if n is None:
            return None
        what = groups.get("what") or ""
        words = frozenset(singular(w) for w in re.split(r" or |\s+", what.strip()) if w and w not in ("a", "an"))
        if kind == "devotion_library":
            dm = re.search(r"where x is your devotion to (white|blue|black|red|green)", line)
            if not dm:
                return None
            return Condition(kind, colour=LETTER_BIT[COLOUR_LETTER[dm[1]]])
        return Condition(kind, n, words, distinct=bool(groups.get("distinct")), counter=groups.get("counter") or "")
    return None


def split_condition(sentence: str, line: str = "") -> tuple[str, Condition | None, bool]:
    """(the sentence without its condition, the condition, whether a
    condition was there). A sentence with a condition that cannot be read
    comes back with (sentence, None, True)."""
    s = sentence.strip()
    if s.startswith("if "):
        # The condition can have commas of its own: try the last comma first.
        commas = [m.start() for m in re.finditer(r", ", s)]
        for k in reversed(commas):
            cond = read_condition(s[3:k], line)
            if cond is not None:
                return s[k + 2:], cond, True
        return s, None, True
    if m := re.search(r" if (?P<c>[^,]+?)\.?$", s):
        cond = read_condition(m["c"], line)
        return (s[:m.start()], cond, True) if cond is not None else (s, None, True)
    return s, None, False
