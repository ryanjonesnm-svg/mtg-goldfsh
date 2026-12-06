"""Spell and permanent effects the engine models (Tier 2), from oracle text."""

from __future__ import annotations

import re

from goldfish.cards.amounts import FOR_EACH_RE, per_each
from goldfish.cards.mana_abilities import parse_production
from goldfish.cards.model import Effect, LandFilter
from goldfish.cards.text import basic_types_in, count_word, line_context

TUTOR_TYPES = ("artifact", "creature", "enchantment", "instant", "sorcery", "planeswalker", "equipment", "aura", "legendary")

# "what" may hold a list of basic land types ("a plains, island, swamp, or mountain card"); other commas end it.
BASIC_LIST_COMMA = r", (?=(?:or )?(?:plains|island|swamp|mountain|forest)\b)"
SEARCH_RE = re.compile(rf"search your library for (?P<what>(?:[^.,]|{BASIC_LIST_COMMA})*?) cards?(?P<after>[^\n]*)")
DRAW_RE = re.compile(r"\b(?:you |target player )?draws? (a|an|one|two|three|four|five|six|seven|x) cards?\b")
DISCARD_RE = re.compile(r"then discard (a|an|one|two|three) cards?")
TO_TOP_RE = re.compile(r"put (a|one|two|three) cards? from your hand on top of your library")
TREASURE_RE = re.compile(r"create (a|an|one|two|three|four|five|x) treasure tokens?")
EXTRA_LAND_RE = re.compile(r"you may play (an|one|two) additional lands?")
LAND_FROM_HAND_RE = re.compile(r"put (a|up to one|up to two) land cards? from your hand onto the battlefield")
REMOVAL_RES = (
    re.compile(r"\b(destroy|exile) (another target|target|all|each|up to)\b"),
    # damage aimed only at a player or opponent is burn for the kill clock (goldfish.cards.kill_effects), not removal
    re.compile(r"deals? \S+ damage to (any target|target (?!(player|opponent)\b(?! or creature))|each creature)"),
    re.compile(r"\bcounter target\b"),
    re.compile(r"return (target|another target|up to \S+ target|all|each) [^.]*to (its|their) owner'?s'? hands?"),
    re.compile(r"target creature gets -\d+/-\d+"),
)


def search_effect(what: str, after: str, notes: list[str]):
    """A 'search your library for ...' clause as an Effect (land search or tutor)."""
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
    types = frozenset(t for t in TUTOR_TYPES if re.search(rf"\b{t}\b", rest))
    leftovers = re.sub(r"\b(" + "|".join(TUTOR_TYPES) + r"|or|and|card|cards|a|an|,)\b", " ", rest).strip(" ,")
    if leftovers:
        notes.append(f"tutor restriction ignored: '{leftovers[:50]}'")
    dest = "hand"
    if "onto the battlefield" in after:
        dest = "battlefield"
    elif "on top" in after:
        dest = "top"
    return Effect("tutor", n=n, types=types, dest=dest)


def _counted(n: int | None, line: str, end: int, notes: list[str]) -> tuple[int, str] | tuple[()] | None:
    """(n, count) for an amount read at line[:end], with a following "for
    each <what>" made a count. None when n is None (X); () when the "for
    each" cannot be counted (noted, and the effect left out)."""
    if n is None:
        return None
    fe = FOR_EACH_RE.match(line, end)
    if not fe:
        return n, ""
    amount = per_each(n, "", fe["what"])
    if amount is None:
        notes.append(f"an amount 'for each {fe['what'][:40]}' the engine cannot count: not modelled")
        return ()
    return amount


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
                effects.append(search_effect(sm["what"], sm["after"], notes))
                used.add(i)
            elif ctx == "activated":
                pass  # read with the card's activated abilities (goldfish.cards.activated)
            else:
                notes.append(f"search not modelled ({ctx}): '{line[:70]}'")
                used.add(i)

        # Draws and Treasure on a trigger or an ability are read with the
        # trigger or ability (goldfish.cards.triggers, goldfish.cards.activated).
        dm = DRAW_RE.search(line)
        if dm and resolves:
            amount = _counted(count_word(dm[1]), line, dm.end(), notes)
            if amount is None:
                notes.append("draw X not modelled")
            elif amount:
                effects.append(Effect("draw", n=amount[0], count=amount[1]))
                if d2 := DISCARD_RE.search(line):
                    effects.append(Effect("discard", n=count_word(d2[1]) or 1))
                if t2 := TO_TOP_RE.search(line):
                    effects.append(Effect("to_top", n=count_word(t2[1]) or 1))
            used.add(i)

        tm = TREASURE_RE.search(line)
        if tm and resolves:
            amount = _counted(count_word(tm[1]), line, tm.end(), notes)
            if amount is None:
                notes.append("X Treasure not modelled")
            elif amount:
                effects.append(Effect("treasure", n=amount[0], count=amount[1]))
            used.add(i)

        if em := EXTRA_LAND_RE.search(line):
            if ctx == "static":
                effects.append(Effect("extra_land_drops", n=count_word(em[1]) or 1))
            elif resolves:
                notes.append("extra land drop this turn only: not modelled")
            used.add(i)

        if lm := LAND_FROM_HAND_RE.search(line):
            if resolves:
                effects.append(Effect("land_from_hand", n=2 if "two" in lm[1] else 1))
            else:
                notes.append(f"land from hand not modelled ({ctx})")
            used.add(i)
    return effects, ritual, used, removal
