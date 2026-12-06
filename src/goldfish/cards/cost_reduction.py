"""Cost reducers (Tier 2): "<which> spells you cast cost {N} less to cast."

Read: a colour (Ruby Medallion), card types (Foundry Inspector, Goblin
Electromancer's instants and sorceries), noncreature or historic spells, a
creature type (Goblin Warchief) and the creature type chosen as it enters
(Herald's Horn, Urza's Incubator), with a mana value floor (It That Heralds
the End), or for the first such spell each turn (Conduit of Ruin). Only the
generic part of a cost goes down, as in the rules. A reducer that grows
("for each"), or takes off coloured mana is noted and left out.

A spell that costs less itself (SelfReduction): "{1} less to cast for each
creature you control", "{X} less, where X is the greatest power among
creatures you control" (The Great Henge), "{3} less if you control a
creature with power 4 or greater" (Bolt Bend)."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from goldfish.cards.amounts import count_rule, for_each_rule
from goldfish.cards.conditions import read_condition
from goldfish.cards.effect_model import Condition, CostReduction, describe_amount
from goldfish.mana.colours import B, G, R, U, W

COLOUR_WORDS = {"white": W, "blue": U, "black": B, "red": R, "green": G}
TYPE_WORDS = ("artifact", "creature", "enchantment", "instant", "sorcery", "planeswalker", "legendary", "kindred", "battle")
REDUCE_RE = re.compile(
    r"^(?P<what>[a-z ,]*?)\bspells(?P<yours> you cast)?(?P<chosen> of the chosen type)?(?: with mana value (?P<mv>\d+) or greater)? "
    r"cost \{(?P<n>\d+)\} less to cast(?P<rest>.*)$"
)
# Conduit of Ruin: "the first creature spell you cast each turn costs {2} less to cast".
FIRST_RE = re.compile(r"^the first (?P<what>[a-z ,]*?)\bspell you cast each turn costs \{(?P<n>\d+)\} less to cast\.?$")
CHOSEN_RE = re.compile(r"^as cardname enters, choose a creature type\.?$")


SELF_RE = re.compile(r"^(?:this spell|cardname) costs \{(?P<n>\d+|x)\} less to cast(?:,? (?:for each (?P<each>.+?)|where x is "
                     r"(?P<rule>.+?)|if (?P<cond>.+?)))?\.?$")


@dataclass(frozen=True)
class SelfReduction:
    """The card's own spell costs less generic mana: `per` for each of what
    `count` counts (an amount rule, goldfish.cards.amounts), or `per` while
    `condition` holds."""

    per: int
    count: str = ""
    condition: Condition | None = None
    x: bool = False  # "{X} less, where X is ..."

    def describe(self) -> str:
        if self.condition is not None:
            return f"costs {{{self.per}}} less while {self.condition.describe()}"
        if self.x:
            return f"costs {{X}} less, X being {describe_amount(0, self.count)}"
        return f"costs {{{self.per}}} less for each of {describe_amount(0, self.count, True)}"


def read_self_reduction(lines: list[str], notes: list[str]) -> tuple[SelfReduction | None, set[int]]:
    """"This spell costs {1} less to cast for each ..." and its kind."""
    for i, line in enumerate(lines):
        m = SELF_RE.match(line)
        if not m:
            continue
        if m["rule"] and m["n"] == "x":
            rule = count_rule(m["rule"])
            if rule:
                return SelfReduction(1, rule, x=True), {i}
        elif m["each"] and m["n"] != "x":
            rule = for_each_rule(re.sub(r" on the battlefield$", " you control", m["each"]))  # only yours in a goldfish
            if rule:
                return SelfReduction(int(m["n"]), rule), {i}
        elif m["cond"] and m["n"] != "x":
            cond = read_condition(m["cond"])
            if cond is not None:
                return SelfReduction(int(m["n"]), condition=cond), {i}
        notes.append(f"its own cost reduction not read: '{line[:70]}'")
        return None, {i}
    return None, set()


def read_cost_reductions(lines: list[str], notes: list[str]) -> tuple[list[CostReduction], set[int]]:
    """The reductions a permanent gives while on the battlefield, and the lines read."""
    out: list[CostReduction] = []
    used: set[int] = set()
    for i, line in enumerate(lines):
        if (fm := FIRST_RE.match(line)) and (r := _which(fm["what"], int(fm["n"]), False)) is not None:
            out.append(replace(r, first=True))
            used.add(i)
            continue
        m = REDUCE_RE.match(line)
        if not m:
            if re.search(r"spells? [^.]*cost[s]? [^.]*less to cast", line) and not line.startswith(("this spell", "cardname")):
                notes.append(f"cost reduction not modelled: '{line[:70]}'")
                used.add(i)
            continue
        used.add(i)
        rest = m["rest"].strip(" .")
        if rest:
            notes.append(f"cost reduction with a condition not modelled: '{line[:70]}'")
            continue
        r = _which(m["what"], int(m["n"]), bool(m["chosen"]))
        if r is None:
            notes.append(f"cost reduction for spells the engine cannot pick out: '{line[:70]}'")
            continue
        out.append(replace(r, min_mv=int(m["mv"])) if m["mv"] else r)
        if r.chosen_type:
            used |= {j for j, ln in enumerate(lines) if CHOSEN_RE.match(ln)}
    return out, used


def _which(what: str, n: int, chosen: bool) -> CostReduction | None:
    words = [w for w in re.split(r"[ ,]+", what.replace(" and ", " ").replace(" or ", " ")) if w]
    colours, types, not_types, subtypes = 0, set(), set(), set()
    colourless = False
    for w in words:
        if w in COLOUR_WORDS:
            colours |= COLOUR_WORDS[w]
        elif w == "colorless":
            colourless = True
        elif w in TYPE_WORDS:
            types.add(w)
        elif w == "historic":
            types |= {"artifact", "legendary", "saga"}
        elif w.startswith("non") and w[3:] in TYPE_WORDS:
            not_types.add(w[3:])
        elif re.fullmatch(r"[a-z]+", w) and w not in ("multicolored", "monocolored", "other", "the", "first", "each"):
            subtypes.add(w)
        else:
            return None
    return CostReduction(n, colours=colours, colourless=colourless, types=frozenset(types), not_types=frozenset(not_types),
                         subtypes=frozenset(subtypes), chosen_type=chosen)
