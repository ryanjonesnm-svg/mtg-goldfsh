"""Activated abilities (Tier 2): "cost: effect" lines other than mana
abilities and equip, and planeswalker loyalty abilities.

A cost is read when it is mana, {T}, {X}, sacrificing the card itself or
returning it to your hand, paying life, or a loyalty change. Any other cost (discarding, removing counters,
sacrificing other permanents) leaves the ability not modelled, and noted.
An ability that sacrifices the card itself is kept; the engine uses one that
wins or fetches lands when it can, and one that draws or makes things (Mind
Stone, Idol of Oblivion) once the card has nothing better to do."""

from __future__ import annotations

import re

from goldfish.cards.effect_model import Activated
from goldfish.cards.effect_text import read_effects
from goldfish.cards.search import SEARCH_RE, search_effect
from goldfish.cards.text import EM_DASH, count_word
from goldfish.mana.cost import parse_cost

MINUS = "−"  # the minus sign of a loyalty cost
ABILITY_WORD = re.compile(rf"^[a-z0-9' \-]+ {EM_DASH} (?=[{{+{MINUS}0-9])")  # an ability word before the cost
LOYALTY_RE = re.compile(rf"^(?P<sign>[+{MINUS}-]?)(?P<n>\d+|x)$")
RESTRICTIONS = ("activate only as a sorcery", "activate only once each turn", "activate only during your turn",
                "activate only once", "any player may activate this ability")
UNSUPPORTED_RESTRICTION = re.compile(r"activate only (?:if|during combat|before|during an opponent's turn|from your graveyard)")


def read_activated(lines: list[str], skip: set[int], planeswalker: bool, notes: list[str],
                   quiet: bool = False) -> tuple[list[Activated], set[int]]:
    """The activated abilities of a permanent's lines, and the lines used.
    skip: lines already read (mana abilities). quiet: note only abilities
    that look like they matter for winning (a land's utility abilities)."""
    out: list[Activated] = []
    used: set[int] = set()
    for i, line in enumerate(lines):
        if i in skip or line.startswith(("equip", "when", "whenever", "at the beginning")):
            continue
        line = ABILITY_WORD.sub("", line)
        colon = line.find(":")
        if colon <= 0 or colon > 90 or "." in line[:colon] or '"' in line[:colon]:
            continue
        cost_text, effect_text = line[:colon].strip(), line[colon + 1:].strip()
        bare = re.sub(r'"[^"]*"', "", effect_text)  # a token's quoted mana ability is the token's (Spawnsire of Ulamog)
        if "add {" in bare or re.search(r"\badd (?:one|two|three) mana\b", bare):
            continue  # a mana ability (read elsewhere, or not at all)
        ability, why = _read_one(cost_text, effect_text, line, planeswalker, notes)
        if ability is None:
            if why and (not quiet or re.search(r"damage|life|poison|proliferate|mill|the game|becomes a|counter", effect_text)):
                notes.append(f"{why}: '{line[:70]}'")
                used.add(i)
            continue
        out.append(ability)
        used.add(i)
    return out, used


def _read_one(cost_text: str, effect_text: str, line: str, planeswalker: bool, notes: list[str]) -> tuple[Activated | None, str]:
    """(the ability, "") or (None, why it was not modelled)."""
    loyalty = None
    x = False
    if planeswalker and (lm := LOYALTY_RE.match(cost_text)):
        x = lm["n"] == "x"
        n = 0 if x else int(lm["n"])
        loyalty = -n if lm["sign"] in (MINUS, "-") else n
        cost = None
        tap = sacrifice = bounce = False
        life = 0
        remove = ("", 0)
    else:
        parsed = _cost(cost_text)
        if parsed is None:
            return None, "ability with a cost the engine does not pay, not modelled"
        cost, tap, sacrifice, bounce, life, x, remove = parsed
    if UNSUPPORTED_RESTRICTION.search(effect_text):
        return None, "ability with a restriction the engine does not check, not modelled"
    if re.search(r"\bbecomes? an? [^.]*creature", effect_text):
        return None, "becomes a creature: not modelled"
    found: list[str] = []
    sm = SEARCH_RE.search(effect_text)
    effect = search_effect(sm["what"], sm["after"], found) if sm else None
    if effect is not None and effect.kind == "land_search":
        effects = (effect,)
        notes.extend(found)
        if "share a land type" in sm["after"]:
            notes.append("lands fetched together need not share a land type here")
    else:
        reading = read_effects(effect_text, resolving=False, x_ok=x, line=line)
        effects = tuple(reading.effects)
        if not effects:
            return None, "ability not modelled"
        notes.extend(reading.notes)
        for s in reading.unread:
            if not s.startswith(RESTRICTIONS):
                notes.append(f"part of an ability not modelled: '{s[:60]}'")
    once = "activate only once" in effect_text
    shown = re.sub(r"[{][^}]+[}]", lambda sym: sym[0].upper(), cost_text).replace("cardname", "it").replace(MINUS, "-")
    return Activated(effects, shown, cost=cost, tap=tap, sacrifice=sacrifice, bounce=bounce, life=life,
                     loyalty=loyalty, x=x, once=once, remove=remove[0], remove_n=remove[1]), ""


REMOVE_RE = re.compile(r"remove (?P<n>an?|one|two|three|four|five|six|seven|eight|\w+) (?P<kind>\+1/\+1|[a-z]+) counters? "
                       r"from (?:cardname|it)")


def _cost(text: str):
    """(mana cost, tap, sacrifice itself, return itself to hand, life, X,
    (kind of counter removed from it, how many)) or None when part of the
    cost is not one the engine pays."""
    tap = sacrifice = bounce = x = False
    life = 0
    mana = ""
    remove = ("", 0)
    for piece in (p.strip() for p in text.split(",")):
        if not piece:
            continue
        if re.fullmatch(r"(?:\{[^}]+\})+", piece):
            symbols = re.findall(r"\{([^}]+)\}", piece)
            if "q" in symbols:
                return None
            tap = tap or "t" in symbols
            rest = [s for s in symbols if s != "t"]
            x = x or "x" in rest
            mana += "".join("{" + s + "}" for s in rest)
        elif piece in ("sacrifice cardname", "sacrifice it"):
            sacrifice = True
        elif piece == "return cardname to its owner's hand":
            bounce = True
        elif m := re.fullmatch(r"pay (\w+) life", piece):
            n = count_word(m[1])
            if n is None:
                return None
            life += n
        elif m := REMOVE_RE.fullmatch(piece):  # "remove a +1/+1 counter from cardname"
            n = count_word(m["n"])
            if n is None:
                return None
            remove = (m["kind"], n)
        else:
            return None
    cost = parse_cost(mana) if mana else None
    if cost is not None and cost.unknown:
        return None
    return cost, tap, sacrifice, bounce, life, x, remove
