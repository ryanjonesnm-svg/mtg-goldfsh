"""Static mana text on a permanent: mana abilities it gives your lands,
creatures or Treasures (Chromatic Lantern, Urborg, Cryptolith Rite, Goldspan
Dragon), Auras that enchant
a land and add to its mana (Wild Growth, Utopia Sprawl), mana doublers
(Zendikar Resurgent, Mana Reflection, Leyline of Abundance, Crypt Ghast), and rocks that
do not untap (Mana Vault, Grim Monolith). The data is in
goldfish.cards.board_mana."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from goldfish.cards.amounts import for_each_rule
from goldfish.cards.board_mana import ManaBonus, ManaGrant
from goldfish.cards.mana_abilities import parse_production
from goldfish.cards.text import BASIC_TYPE_BITS
from goldfish.mana.colours import WUBRG

BASIC = r"(?P<basic>plains|island|swamp|mountain|forest)"
GRANT_RE = re.compile(r'^(?P<who>lands|creatures) you control have "\{t\}: add (?P<prod>[^"]+?)\.?"\.?$')
TREASURE_GRANT_RE = re.compile(r'^treasures you control have "(?:\{t\}, )?sacrifice (?:cardname|this artifact|this token): '
                               r'add (?P<prod>[^"]+?)\.?"\.?$')  # Goldspan Dragon
ENCHANTED_GRANT_RE = re.compile(r'^enchanted (?:land|plains|island|swamp|mountain|forest) has "\{t\}: add (?P<prod>[^"]+?)\.?"\.?$')
LAND_TYPE_RE = re.compile(rf"^each land is an? {BASIC} in addition to its other land types\.?$")
EVERY_TYPE_RE = re.compile(r"^lands you control are every basic land type in addition to their other types\.?$")
ENCHANT_LAND_RE = re.compile(r"^enchant (?P<what>land|plains|island|swamp|mountain|forest)$")
AURA_BONUS_RE = re.compile(r"^whenever enchanted (?:land|plains|island|swamp|mountain|forest) is tapped for mana, "
                           r"its controller adds an additional (?P<prod>.+?)\.?$")
SAME_RE = re.compile(r"^whenever (?:you tap|a player taps) a land for mana, (?:add|that player adds) (?:one|an additional) mana "
                     r"of any type that land produced\.?$")
CREATURE_BONUS_RE = re.compile(r"^whenever you tap a creature for mana, add an additional (?P<prod>(?:\{[wubrgc]\})+)\.?$")
TYPE_BONUS_RE = re.compile(rf"^whenever you tap an? {BASIC} for mana, add an additional (?P<prod>(?:\{{[wubrgc]\}})+)\.?$")
# Forsaken Monument: "whenever you tap a permanent for {c}, add an additional {c}".
FOR_ONE_RE = re.compile(r"^whenever you tap a permanent for (?P<for>\{[wubrgc]\}), add an additional (?P<prod>(?:\{[wubrgc]\})+)\.?$")
TIMES_RE = re.compile(r"^if you tap a permanent for mana, it produces (?P<k>twice|three times) as much of that mana instead\.?$")
NO_UNTAP_RE = re.compile(r"^cardname doesn't untap during your untap step\.?$")
UNTAP_COST_RE = re.compile(r"^(?:\{(?P<n>\d+)\}: untap cardname|at the beginning of your upkeep, you may pay \{(?P<m>\d+)\}\. "
                           r"if you do, untap cardname)\.?$")
TAPPED_DAMAGE_RE = re.compile(r"^at the beginning of your draw step, if cardname is tapped, it deals \d+ damage to you\.?$")
CHOOSE_COLOUR_RE = re.compile(r"^as cardname enters, choose a colou?r\.?$")


@dataclass
class ManaStatics:
    grants: list[ManaGrant] = field(default_factory=list)
    bonuses: list[ManaBonus] = field(default_factory=list)
    no_untap: bool = False
    enchant_land: frozenset[str] | None = None  # an Aura that enchants a land: the land types it needs (empty: any land)
    used: set[int] = field(default_factory=set)


def _units(prod: str) -> tuple[tuple[int, ...], ...] | None:
    alts, rest = parse_production(prod, WUBRG)
    return tuple(tuple(a) for a in alts) if alts and not rest else None


def read_mana_statics(lines: list[str], notes: list[str]) -> ManaStatics:
    """Read the static mana text of a permanent's lines."""
    out = ManaStatics()
    chosen_colour = any("the chosen color" in ln for ln in lines)
    for i, line in enumerate(lines):
        if m := GRANT_RE.match(line):
            units = _units(m["prod"])
            if units is None:
                continue
            out.grants.append(ManaGrant(m["who"], units))
        elif m := TREASURE_GRANT_RE.match(line):
            units = _units(m["prod"])
            if units is None:
                continue
            out.grants.append(ManaGrant("treasures", units))
        elif m := ENCHANTED_GRANT_RE.match(line):
            units = _units(m["prod"])
            if units is None:
                continue
            out.grants.append(ManaGrant("enchanted", units))
        elif m := LAND_TYPE_RE.match(line):
            out.grants.append(ManaGrant("lands", ((BASIC_TYPE_BITS[m["basic"]],),)))
            notes.append(f"lands gain the {m['basic'].title()} type for its mana only; other things that count the type do not see it")
        elif EVERY_TYPE_RE.match(line):
            out.grants.append(ManaGrant("lands", ((WUBRG,),)))
            notes.append("lands gain every basic land type for the mana only; other things that count land types do not see it")
        elif m := ENCHANT_LAND_RE.match(line):
            out.enchant_land = frozenset() if m["what"] == "land" else frozenset({m["what"]})
        elif m := AURA_BONUS_RE.match(line):
            bonus = _aura_bonus(m["prod"], chosen_colour)
            if bonus is None:
                continue
            out.bonuses.append(bonus)
        elif SAME_RE.match(line):
            out.bonuses.append(ManaBonus("lands", same=True))
            notes.append("the extra mana is any type the land could make, not only the type it made")
        elif m := CREATURE_BONUS_RE.match(line):
            units = _units(m["prod"])
            if units is None or len(units) != 1:
                continue
            out.bonuses.append(ManaBonus("creatures", units=units[0]))
        elif m := TYPE_BONUS_RE.match(line):
            units = _units(m["prod"])
            if units is None or len(units) != 1:
                continue
            out.bonuses.append(ManaBonus("lands", units=units[0], land_type=m["basic"]))
        elif m := FOR_ONE_RE.match(line):
            units, only = _units(m["prod"]), _units(m["for"])
            if units is None or len(units) != 1 or only is None or len(only) != 1 or len(only[0]) != 1:
                continue
            out.bonuses.append(ManaBonus("permanents", units=units[0], only=only[0][0]))
        elif m := TIMES_RE.match(line):
            out.bonuses.append(ManaBonus("permanents", times=2 if m["k"] == "twice" else 3))
            notes.append("a land that taps for one of two colours may make one of each here, not two of the one it made")
        elif NO_UNTAP_RE.match(line):
            out.no_untap = True
        elif CHOOSE_COLOUR_RE.match(line) and chosen_colour:
            pass
        else:
            continue
        out.used.add(i)
    if out.no_untap:
        for i, line in enumerate(lines):
            if m := UNTAP_COST_RE.match(line):
                out.used.add(i)
                notes.append(f"untapping it costs {{{m['n'] or m['m']}}}, at least the mana it makes, so it is never untapped")
            elif TAPPED_DAMAGE_RE.match(line):
                out.used.add(i)
                notes.append("the damage it deals you while tapped is not modelled (your own life matters little in a goldfish)")
    if out.enchant_land is None:
        # Without an Aura's land, "enchanted land" text does nothing: leave it to be noted as ignored.
        out.used -= {i for i, ln in enumerate(lines) if ln.startswith(("enchanted ", "whenever enchanted "))}
        out.grants = [g for g in out.grants if g.scope != "enchanted"]
        out.bonuses = [b for b in out.bonuses if b.scope != "enchanted"]
    return out


def _aura_bonus(prod: str, chosen_colour: bool) -> ManaBonus | None:
    """"its controller adds an additional {G}" and the like."""
    if re.fullmatch(r"one mana of the chosen colou?r", prod) and chosen_colour:
        return ManaBonus("enchanted", chosen_colour=True)
    if m := re.fullmatch(r"(?P<sym>\{[wubrgc]\}) for each (?P<each>.+)", prod):
        rule = for_each_rule(re.sub(r" on the battlefield$", " you control", m["each"]))
        units = _units(m["sym"])
        return ManaBonus("enchanted", units=units[0], count=rule) if rule and units else None
    units = _units(prod)
    if units is None or len(units) != 1:
        return None
    return ManaBonus("enchanted", units=units[0])
