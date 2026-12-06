"""What a spell does, or a permanent does as it enters, that is not in the
effect vocabulary (goldfish.cards.effect_text): searches, a spell's own mana
(a ritual), extra land drops, lands put from hand, and removal (which marks a
card as held)."""

from __future__ import annotations

import re
from dataclasses import replace

from goldfish.cards.effect_text import optional_cost
from goldfish.cards.mana_abilities import parse_production
from goldfish.cards.model import Condition, Effect
from goldfish.cards.search import SEARCH_RE, search_effect
from goldfish.cards.text import count_word, line_context

EXTRA_LAND_RE = re.compile(r"(?:you|each player) may play (an|one|two) additional lands?")
LAND_FROM_HAND_RE = re.compile(r"put (a|up to one|up to two) land cards? from your hand onto the battlefield")
REMOVAL_RES = (
    re.compile(r"\b(destroy|exile) (another target|target|all|each|up to)\b"),
    # damage aimed only at a player or opponent is burn for the kill clock (goldfish.cards.kill_effects), not removal
    re.compile(r"deals? \S+ damage to (any target|target (?!(player|opponent)\b(?! or creature))|each creature)"),
    re.compile(r"\bcounter target\b"),
    re.compile(r"return (target|another target|up to \S+ target|all|each) [^.]*to (its|their) owner'?s'? hands?"),
    re.compile(r"target creature gets [+-]\d+/-\d+"),  # Spatial Contortion: +3/-3
)
# An edict or All Is Dust: removal on an instant or sorcery that does nothing
# else to opponents (Crackling Doom's damage is read for the kill clock instead).
EDICT_RE = re.compile(r"\b(?:each|target) (?:player|opponent) sacrifices\b")


PAID_RE = re.compile(r"(you may [^.]+)\. (?:if|when) you do, $")


def _paid_search(before: str, search: Effect | None, notes: list[str]) -> list[Effect]:
    """A search after an optional cost ("you may sacrifice a land. if you do,
    search ..."): the cost, then the search if it was paid."""
    if search is None:
        return []
    if not (pm := PAID_RE.search(before)):
        return [search]
    cost = optional_cost(pm[1])
    if cost is None:
        notes.append(f"search after an optional cost not modelled: '{pm[1][:50]}'")
        return []
    return [cost, replace(search, condition=Condition("paid"))]


def classify_spell_text(lines: list[str], is_spell: bool, identity: int, notes: list[str]):
    """Returns (effects, ritual_units, used_line_indices, removal_hit)."""
    effects: list[Effect] = []
    ritual: tuple[int, ...] = ()
    used: set[int] = set()
    removal = False
    for i, line in enumerate(lines):
        ctx = line_context(line, is_spell)
        resolves = ctx in ("spell", "etb")
        # Only removal that happens on cast or entry; a planeswalker's loyalty
        # ability or a creature's activated ability does not make it removal.
        if resolves and any(rx.search(line) for rx in REMOVAL_RES):
            removal = True
            used.add(i)

        if is_spell and ctx == "spell":
            rm = re.search(r"(?:^|\. )add (.+)$", line)
            if rm:
                alts, _rest = parse_production(rm[1], identity)
                if alts:
                    ritual = alts[0]
                    used.add(i)
                    if len(alts) > 1:
                        notes.append("ritual with a choice of outputs: first option used")

        for sm in SEARCH_RE.finditer(line):
            if resolves:
                effects.extend(_paid_search(line[:sm.start()], search_effect(sm["what"], sm["after"], notes), notes))
                used.add(i)
            elif ctx == "activated" or (ctx in ("trigger", "upkeep") and not is_spell):
                pass  # read with the card's activated or triggered abilities (goldfish.cards.activated, .triggers)
            else:
                notes.append(f"search not modelled ({ctx}): '{line[:70]}'")
                used.add(i)

        if em := EXTRA_LAND_RE.search(line):
            if ctx == "static":
                effects.append(Effect("extra_land_drops", n=count_word(em[1]) or 1))
            elif resolves:
                effects.append(Effect("extra_land_now", n=count_word(em[1]) or 1))
            used.add(i)

        if lm := LAND_FROM_HAND_RE.search(line):
            if resolves:
                effects.append(Effect("land_from_hand", n=2 if "two" in lm[1] else 1))
            else:
                notes.append(f"land from hand not modelled ({ctx})")
            used.add(i)
    return effects, ritual, used, removal
