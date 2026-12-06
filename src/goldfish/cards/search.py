"""Library searches: "search your library for ... card(s)", as a land
search (to the battlefield or hand) or a tutor (to hand, battlefield or the
top of the library). Spells and entering permanents are read by
goldfish.cards.effects; triggered and activated abilities by
goldfish.cards.effect_text."""

from __future__ import annotations

import re

from goldfish.cards.model import Effect, LandFilter
from goldfish.cards.text import basic_types_in, count_word

# Land types other than the basic ones, which a land search cannot filter by (Maze's End finds a Gate).
LAND_SUBTYPES = ("gate", "desert", "cave", "sphere", "locus", "lair", "town", "mine", "power-plant", "tower", "urza's")
TUTOR_TYPES = ("artifact", "creature", "enchantment", "instant", "sorcery", "planeswalker", "equipment", "aura", "legendary")

# "what" may hold a list of basic land types ("a plains, island, swamp, or mountain card"); other commas end it.
BASIC_LIST_COMMA = r", (?=(?:or )?(?:plains|island|swamp|mountain|forest)\b)"
SEARCH_RE = re.compile(rf"search your library for (?P<what>(?:[^.,]|{BASIC_LIST_COMMA})*?) cards?(?P<after>[^\n]*)")


def search_effect(what: str, after: str, notes: list[str]) -> Effect | None:
    """A 'search your library for ...' clause as an Effect (land search or
    tutor), or None (noted) for a land type the engine cannot pick out."""
    cm = re.match(r"(up to )?(a|an|one|two|three|x)\b\s*(.*)$", what.strip())
    n = 1
    rest = what
    if cm:
        if cm[2] == "x":
            notes.append("search for X cards: modelled as 1")
            n = 1
        else:
            n = count_word(cm[2]) or 1
        rest = cm[3]
    land_words = re.search(r"\b(land|plains|island|swamp|mountain|forest)s?\b", rest)
    after = after.lower()
    if land_words and not re.search(r"\b(creature|artifact|enchantment|instant|sorcery)\b", rest):
        filt = LandFilter(basic_types_in(rest), "basic" in rest)
        if "put one onto the battlefield tapped and the other into your hand" in after or (
            "put one onto the battlefield" in after and "into your hand" in after
        ):
            return Effect("land_search", n=1, n_hand=max(0, n - 1), tapped="tapped" in after, land=filt)
        if "onto the battlefield" in after:
            return Effect("land_search", n=n, tapped="onto the battlefield tapped" in after, land=filt)
        return Effect("land_search", n=0, n_hand=n, land=filt)
    if lt := re.search(rf"\b({'|'.join(LAND_SUBTYPES)})s?\b", rest):
        notes.append(f"search for a {lt[1].title()} card not modelled (a land type the engine cannot pick out)")
        return None
    types = frozenset(t for t in TUTOR_TYPES if re.search(rf"\b{t}\b", rest))
    leftovers = re.sub(r"\b(" + "|".join(TUTOR_TYPES) + r"|or|and|card|cards|a|an|,)\b", " ", rest).strip(" ,")
    if leftovers:
        notes.append(f"tutor restriction ignored: '{leftovers[:50]}'")
    if wm := re.match(r"^ with ([^,.]+)", after):  # "a creature card with mana value 7 or greater"
        notes.append(f"tutor restriction ignored: 'with {wm[1][:45]}'")
    dest = "hand"
    if re.search(r"onto the battlefield(?: tapped)? if it's an? [a-z]+ card\. otherwise, put it into your hand", after):
        dest = "hand"  # Archdruid's Charm: only a land goes onto the battlefield, and the tutor takes the other type
    elif "onto the battlefield" in after:
        dest = "battlefield"
    elif "on top" in after:
        dest = "top"
    elif "into your graveyard" in after:  # Entomb, Buried Alive
        dest = "graveyard"
    return Effect("tutor", n=n, types=types, dest=dest)
