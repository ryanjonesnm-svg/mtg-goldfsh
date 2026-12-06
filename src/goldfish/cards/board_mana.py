"""Mana that depends on the board, as data, and reading what such an ability
adds. The engine works it out each time it gathers the mana pool
(goldfish.engine.mana_pool).

    BoardMana  one mana ability whose use or output depends on the board:
               counted ("{T}: Add {G} for each creature you control"), its
               colour taken from the board ("any type a land you control
               could produce"), usable only under a condition ("activate
               only if you control five or more lands"), or spent only on
               some spells ("spend this mana only to cast a creature spell")
    SpendOnly  what restricted mana may pay for
    ManaGrant  a mana ability a permanent gives your lands or creatures
               (Chromatic Lantern, Urborg, Cryptolith Rite) or the land it
               enchants (Gift of Paradise)
    ManaBonus  extra mana when something is tapped for mana: an Aura on a
               land (Wild Growth), your lands or creatures (Zendikar
               Resurgent, Leyline of Abundance), or every permanent made
               to produce more (Mana Reflection)
    SacOutlet  mana for sacrificing a permanent of a type (Ashnod's Altar,
               Phyrexian Altar, Krark-Clan Ironworks)"""

from __future__ import annotations

import re
from dataclasses import dataclass

from goldfish.cards.amounts import count_rule, for_each_rule
from goldfish.cards.effect_model import CHOSEN_TYPE, Condition
from goldfish.cards.text import CARD_TYPES, singular
from goldfish.mana.colours import WUBRG, letters_of, mask_of
from goldfish.mana.sources import ManaOption


def describe_units(units: tuple[int, ...]) -> str:
    return "".join("{" + (letters_of(u) if u.bit_count() == 1 else letters_of(u) + "*") + "}" for u in units)


@dataclass(frozen=True)
class SpendOnly:
    """Restricted mana pays only for a spell that has one of `types` (empty:
    any), one of `subtypes` (CHOSEN_TYPE: the type chosen as it entered), and
    is legendary, multicoloured or colourless when those are set. Activating
    abilities with it is not modelled."""

    types: frozenset[str] = frozenset()
    subtypes: frozenset[str] = frozenset()
    legendary: bool = False
    multicolour: bool = False
    colourless: bool = False

    def allows(self, types: frozenset[str], subtypes: frozenset[str], colours: int, chosen: str | None) -> bool:
        if self.types and not types & self.types:
            return False
        if self.subtypes:
            wanted = (self.subtypes - {CHOSEN_TYPE}) | ({chosen} if CHOSEN_TYPE in self.subtypes and chosen else set())
            if not subtypes & wanted:
                return False
        if self.legendary and "legendary" not in types:
            return False
        if self.multicolour and (colours & WUBRG).bit_count() < 2:
            return False
        return not (self.colourless and colours & WUBRG)

    def describe(self) -> str:
        words = []
        if self.legendary:
            words.append("legendary")
        if self.multicolour:
            words.append("multicoloured")
        if self.colourless:
            words.append("colourless")
        words.append(" or ".join(sorted(t.title() for t in self.subtypes - {CHOSEN_TYPE})))
        words.append(" or ".join(sorted(self.types)) if self.types else "")
        text = " ".join(w for w in words if w) + " spells"
        if CHOSEN_TYPE in self.subtypes:
            text += " of the chosen type (the deck's most common creature type)"
        return "spent only on " + text


@dataclass(frozen=True)
class BoardMana:
    """One mana ability worked out from the board.

    options: its output when fixed. count: otherwise an amount rule
    (goldfish.cards.amounts) for how many units of `mask` it adds;
    one_colour: those units are all one colour, chosen as it is tapped.
    colours: a rule for the colour of its one unit instead: "lands" (any
    type a land you control could produce), "legendary" (a colour among your
    legendary permanents), "legendary_cp" (among your legendary creatures and
    planeswalkers), "each_among" (one mana of each colour among your
    permanents: Bloom Tender), "chosen" (the colour chosen as it entered:
    the one the deck's costs ask for most; with `mask`, that colour or one
    other than it, as a Thriving land's). input and input_pips: generic and coloured
    mana paid into it (Nykthos's {2}, Selvala's {G}). condition:
    usable only while it holds. spend: what its mana may pay for."""

    options: tuple[ManaOption, ...] = ()
    count: str = ""
    mask: int = 0
    one_colour: bool = False
    colours: str = ""
    input: int = 0
    input_pips: tuple[int, ...] = ()
    condition: Condition | None = None
    spend: SpendOnly | None = None

    @property
    def colours_made(self) -> int:
        """The colours it makes whatever the board, for counting sources: 0
        when the board decides its colour or its mana pays only for some spells."""
        if self.spend is not None or (self.colours and self.colours != "chosen"):
            return 0
        m = self.mask
        for o in self.options:
            for u in o.units:
                m |= u
        return m

    def describe(self) -> str:
        if self.options:
            text = " or ".join(describe_units(o.units) for o in self.options)
        elif self.colours:
            text = {"lands": "one mana of a type a land you control could produce",
                    "legendary": "one mana of a colour among your legendary permanents",
                    "legendary_cp": "one mana of a colour among your legendary creatures and planeswalkers",
                    "each_among": "one mana of each colour among your permanents",
                    "chosen": "one mana of the chosen colour (the one the deck's costs ask for most"
                              + (f", other than {letters_of(self.mask)})" if self.mask else ")")}[self.colours]
            if self.colours == "chosen" and self.mask:
                text = describe_units((self.mask,)) + " or " + text
        else:
            unit = f"one colour of {letters_of(self.mask)}" if self.one_colour else describe_units((self.mask,))
            text = f"{unit} for each {describe_count(self.count)}"
        paid = (f"{{{self.input}}}" if self.input else "") + "".join("{" + "/".join(letters_of(p)) + "}" for p in self.input_pips)
        text = "taps for " + text + (f" (paying {paid})" if paid else "")
        if self.condition is not None:
            text += f", only while {self.condition.describe()}"
        if self.spend is not None:
            text += ", " + self.spend.describe()
        return text


def describe_count(rule: str) -> str:
    if rule == "devotion:each":
        return "point of devotion to that colour"
    if rule == "control:" + CHOSEN_TYPE:
        return "creature you control of the chosen type (the deck's most common creature type)"
    if rule.startswith("control:"):
        return f"{rule[8:]} you control"
    if rule.startswith("devotion:"):
        return f"point of devotion to {letters_of(mask_of([rule[9:].upper()]))}"
    if rule.startswith("counters_self:"):
        return f"{rule[14:]} counter on it"
    if rule in ("power_self", "power_it"):
        return "point of its power"
    if rule == "max_power":
        return "point of the greatest power among your creatures"
    return rule


@dataclass(frozen=True)
class ManaGrant:
    """A mana ability given to others. scope: "lands" or "creatures" (yours),
    "enchanted" (the land this Aura enchants) or "treasures" (yours, a
    better ability for the same sacrifice). options: what the new ability
    makes, as unit tuples. note says what of the text is
    left out (a land type is given for its mana only)."""

    scope: str
    options: tuple[tuple[int, ...], ...]

    def describe(self) -> str:
        made = " or ".join(describe_units(o) for o in self.options)
        if self.scope == "treasures":
            same = len(self.options) == 5 and all(len(set(o)) == 1 and len(o) == len(self.options[0]) for o in self.options)
            what = f"{len(self.options[0])} mana of any one colour" if same else made
            return f"your Treasures make {what} each when sacrificed"
        if self.scope == "enchanted":
            return f"the enchanted land also taps for {made}"
        return f"your {self.scope} also tap for {made}" + (" (summoning sick creatures cannot)" if self.scope == "creatures" else "")


@dataclass(frozen=True)
class SacOutlet:
    """"Sacrifice a creature: Add {C}{C}" (Ashnod's Altar): a token of yours
    of one of `types` may be sacrificed for this mana, tapped or summoning
    sick too. The engine sacrifices tokens only, never a card, and only for
    mana a spell or ability needs once nothing else pays it."""

    types: frozenset[str]
    options: tuple[tuple[int, ...], ...]

    def describe(self) -> str:
        made = " or ".join(describe_units(o) for o in self.options)
        what = " or ".join(sorted(self.types))
        return f"sacrifice {'an' if what[0] in 'aeiou' else 'a'} {what} token for {made} when a cost needs it (never a card)"


@dataclass(frozen=True)
class ManaBonus:
    """Extra mana when a permanent is tapped for mana. scope: "enchanted"
    (the land this Aura enchants), "lands", "creatures" or "permanents"
    (yours). units: mana added each time (chosen_colour: one unit of the
    colour chosen as it entered, set when the deck is prepared), count: units
    repeated that many times ("{G} for each Elf"); same: one more mana of a
    type it made (Zendikar Resurgent); times: it makes that many times as
    much (Mana Reflection 2, Nyxbloom Ancient 3); only: the bonus comes only
    when it is tapped for that mana (Forsaken Monument: {C}), once a tap;
    land_type: only a land of that basic type (Crypt Ghast: a Swamp)."""

    scope: str
    units: tuple[int, ...] = ()
    count: str = ""
    same: bool = False
    times: int = 1
    chosen_colour: bool = False
    only: int = 0
    land_type: str = ""

    def describe(self) -> str:
        who = {"enchanted": "the enchanted land", "lands": "each land you tap for mana",
               "creatures": "each creature you tap for mana", "permanents": "each permanent you tap for mana"}[self.scope]
        if self.times > 1:
            return f"{who} makes {self.times} times as much"
        if self.same:
            return f"{who} makes one more mana of a colour it could make"
        if self.chosen_colour:
            extra = "one more mana of the chosen colour (the colour the deck's costs ask for most)"
        else:
            extra = "an extra " + describe_units(self.units)
            if self.count:
                extra += f" for each {describe_count(self.count)}"
        if self.only:
            who = who.replace("for mana", "for " + describe_units((self.only,)))
        if self.land_type:
            who = who.replace("land", self.land_type.title())
        return f"{who} makes {extra}"


# --- reading what a mana ability adds ------------------------------------------------------

SPEND_RE = re.compile(r"^spend this mana only to cast (?P<what>.+?) spells?(?P<chosen> of the chosen type)?"
                      r"(?:, and that spell can't be countered| or activate .+)?\.?$")


def read_spend(text: str) -> SpendOnly | None:
    """"spend this mana only to cast a creature spell of the chosen type": what
    it may pay for, or None when the restriction is not one read here."""
    m = SPEND_RE.match(text.strip())
    if not m:
        return None
    what = " ".join(re.sub(r"\b(?:an?|spells?)\b", " ", m["what"]).split())  # "a dragon spell or an omen spell"
    types, subtypes = set(), set()
    flags = {"legendary": False, "multicolored": False, "colorless": False}
    for w in re.split(r" or | and |\s+", what):
        if not w:
            continue
        if w in flags:
            flags[w] = True
        elif w in CARD_TYPES:
            types.add("kindred" if w == "tribal" else w)
        elif re.fullmatch(r"[a-z]+", w):
            subtypes.add(singular(w))
        else:
            return None
    if m["chosen"]:
        subtypes.add(CHOSEN_TYPE)
    return SpendOnly(frozenset(types), frozenset(subtypes), flags["legendary"], flags["multicolored"], flags["colorless"])


SYMBOL = r"\{(?P<sym>[wubrgc])\}"
COUNTED_RES = (
    # "{G} for each creature you control", "{C} for each charge counter on cardname"
    (re.compile(rf"^{SYMBOL} for each (?P<each>.+?)$"), "each"),
    # "an amount of {G} equal to your devotion to green"
    (re.compile(rf"^an amount of {SYMBOL} equal to (?P<rule>.+?)$"), "rule"),
    # "X mana of any one color, where X is cardname's power"
    (re.compile(r"^x mana of any one colou?r, where x is (?P<rule>.+?)$"), "one"),
    (re.compile(r"^x mana in any combination of colou?rs, where x is (?P<rule>.+?)$"), "any"),
)
COLOUR_RULES = (
    (re.compile(r"^one mana of any type that a land you control could produce$"), "lands"),
    (re.compile(r"^one mana of any colou?r among legendary creatures and planeswalkers you control$"), "legendary_cp"),
    (re.compile(r"^one mana of any colou?r among legendary permanents you control$"), "legendary"),
    (re.compile(r"^one mana of the chosen colou?r$"), "chosen"),
)


def read_board_production(prod: str) -> BoardMana | None:
    """A mana ability's output worked out from the board, or None when it is
    not one read here."""
    prod = prod.strip().rstrip(".").strip()
    if m := re.fullmatch(r"\{([wubrg])\} or one mana of the chosen colou?r", prod):  # a Thriving land
        return BoardMana(colours="chosen", mask=mask_of([m[1].upper()]))
    for rx, rule in COLOUR_RULES:
        if rx.match(prod):
            return BoardMana(colours=rule)
    for rx, kind in COUNTED_RES:
        m = rx.match(prod)
        if not m:
            continue
        if kind == "each":
            # In a goldfish only you have permanents, so "on the battlefield" counts yours.
            what = re.sub(r" on the battlefield$", " you control", m["each"])
            rule = for_each_rule(what)
        else:
            rule = count_rule(m["rule"])
        if not rule:
            return None
        if kind in ("each", "rule"):
            return BoardMana(count=rule, mask=mask_of([m["sym"].upper()]))
        return BoardMana(count=rule, mask=WUBRG, one_colour=kind == "one")
    return None

