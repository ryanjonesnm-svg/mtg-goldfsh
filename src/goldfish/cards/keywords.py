"""Keyword lines ("flying, vigilance", "delve"): which keywords the
simulator models, which do nothing in a goldfish, and which are left out, so
a card with a keyword the engine ignores says so in its notes."""

from __future__ import annotations

import re

from goldfish.cards.text import is_keyword_line

# Read elsewhere: combat stats (goldfish.cards.combat), storm, auras and
# equipment, alternative costs (goldfish.cards.alt_costs) and deck building.
MODELLED = frozenset({
    "haste", "double strike", "infect", "lifelink", "defender", "toxic", "poisonous", "storm", "enchant", "equip",
    "delve", "convoke", "improvise", "affinity for artifacts", "affinity for creatures", "affinity for lands",
    "affinity for equipment", "affinity for tokens",
    "partner", "friends forever", "choose a background", "doctor's companion", "riot", "evolve", "jump-start", "retrace",
})

# Keywords that only matter against blockers, removal or an opponent's
# permanents, none of which a goldfish has.
NO_GOLDFISH_EFFECT = frozenset({
    "flying", "reach", "vigilance", "trample", "menace", "deathtouch", "first strike", "indestructible", "hexproof", "shroud",
    "flash", "split second", "shadow", "fear", "intimidate", "horsemanship", "skulk", "banding", "flanking", "annihilator",
    "devoid", "can't be blocked", "wither", "plainswalk", "islandwalk", "swampwalk", "mountainwalk", "forestwalk", "landwalk",
    "protection", "ward", "hexproof from", "trample over planeswalkers",
})


def _keyword(word: str) -> str:
    word = re.sub(r" \d+$", "", word.strip())  # "annihilator 2", "toxic 1"
    if word.startswith(("protection from", "hexproof from")):
        return word.split(" from")[0]
    if word.startswith("ward"):
        return "ward"
    if word.startswith("enchant "):
        return "enchant"
    if word.startswith("partner with "):
        return "partner"
    if word.endswith("walk"):
        return "landwalk"
    return word


def unmodelled_keywords(lines: list[str]) -> list[str]:
    """Keywords on keyword lines that the engine neither models nor can
    ignore safely ("prowess", "changeling", "exalted")."""
    out = []
    for line in lines:
        if not is_keyword_line(line):
            continue
        for word in re.split(r",\s*|;\s*", line):
            k = _keyword(word)
            if k and k not in MODELLED and k not in NO_GOLDFISH_EFFECT and k not in out:
                out.append(k)
    return out
