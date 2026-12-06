"""What card text does, as data: effects, the conditions on them, triggered
abilities and activated abilities. The readers that build these from oracle
text are effect_text.py, conditions.py, triggers.py and activated.py; the
engine carries them out."""

from __future__ import annotations

from dataclasses import dataclass

from goldfish.mana.colours import letters_of
from goldfish.mana.cost import Cost

COLOUR_NAMES = {"W": "white", "U": "blue", "B": "black", "R": "red", "G": "green"}


@dataclass(frozen=True)
class LandFilter:
    """Which lands a search can find. Empty subtypes means any land."""

    subtypes: frozenset[str] = frozenset()
    basic_only: bool = False

    def describe(self) -> str:
        what = " or ".join(sorted(t.title() for t in self.subtypes)) if self.subtypes else "land"
        return ("basic " if self.basic_only else "") + what


@dataclass(frozen=True)
class Condition:
    """A condition the engine checks when an effect would happen.

    kinds: control (n or more permanents of a type in `what`, of different
    names when `distinct`), named (n or more copies of this card), life,
    life_exact, life_start (at least your starting life), graveyard (n or more
    cards, creature cards when `what` is creature), creature_power (a creature
    with power n or more), counters (n or more `counter` counters on this
    permanent), hand_exact, library_empty, library_at_least, poison (an
    opponent has n or more poison counters), devotion_library (your devotion
    to `colour` is at least the cards in your library), barren (no other
    permanents and no cards in hand), colours_among, card_types_among,
    coalition (a land of each basic type and a creature of each colour). Every
    condition in `also` must hold too."""

    kind: str
    n: int = 0
    what: frozenset[str] = frozenset()
    distinct: bool = False
    counter: str = ""
    colour: int = 0
    also: tuple[Condition, ...] = ()

    def describe(self) -> str:
        text = self._describe_one()
        for c in self.also:
            text += " and " + c.describe()
        return text

    def _describe_one(self) -> str:
        what = " or ".join(sorted(self.what))
        k, n = self.kind, self.n
        texts = {
            "control": f"you control {n}+ {what}" + (" with different names" if self.distinct else ""),
            "named": f"you control {n}+ copies of it (copies are not modelled, so never)",
            "life": f"you have {n}+ life",
            "life_exact": f"you have exactly {n} life",
            "life_start": "your life is at least your starting life",
            "graveyard": f"{n}+ {what + ' ' if what else ''}cards in your graveyard",
            "creature_power": f"you control a creature with power {n}+",
            "counters": f"it has {n}+ {self.counter} counters",
            "hand_exact": f"you have exactly {n} cards in hand",
            "library_empty": "your library is empty",
            "library_at_least": f"{n}+ cards in your library",
            "poison": f"an opponent has {n}+ poison counters",
            "devotion_library": f"your devotion to {COLOUR_NAMES.get(letters_of(self.colour), '?')} is at least the cards in your library",
            "barren": "you control nothing else and have no cards in hand",
            "colours_among": f"{n}+ colours among your permanents",
            "card_types_among": f"{n}+ card types among your permanents and graveyard",
            "coalition": "you control a land of each basic type and a creature of each colour",
        }
        return texts.get(k, k)


def describe_amount(n: int, count: str, many: bool = False) -> str:
    """An effect's amount for the report: the number, or the rule that counts it."""
    if not count:
        return str(n)
    if "*" in count:  # "two for each elf you control"
        k, rule = count.split("*", 1)
        return f"{k} times {describe_amount(0, rule, many)}"
    if count.startswith("counters_self:"):
        return f"the {count[14:]} counters on it"
    if count == "that":
        return "that many" if many else "that much"
    if count == "x":
        return "X"
    if count.startswith("control:"):
        return f"the number of {count[8:]}s you control"
    if count.startswith("devotion:"):
        return f"your devotion to {COLOUR_NAMES.get(count[9:].upper(), '?')}"
    return {"hand": "the cards in your hand", "graveyard": "the cards in your graveyard",
            "graveyard:creature": "the creature cards in your graveyard", "power_self": "its power",
            "half_library": "half their library", "opponents": "the opponents still in",
            "max_power": "the greatest power among your creatures"}.get(count, count)


@dataclass(frozen=True)
class Effect:
    """Something a card does: when it resolves or enters, when one of its
    triggers fires, or when one of its abilities is activated. extra_land_drops
    is static: it applies while the card is on the battlefield.

    kinds: draw, discard, to_top, land_search, tutor, treasure,
    extra_land_drops, land_from_hand, and for winning the game damage_each
    (each opponent loses n life), damage_one (one opponent, or the player the
    trigger names when `that`), gain_life, lose_life (you lose n life),
    poison_each, poison_one, proliferate (n times), mill_each, mill_one,
    lose_game (one opponent, or each when scope is "each"), win_game, tokens
    (n creature tokens), counters_self (n `counter` counters on this
    permanent), plus_counters (+1/+1 counters on your creatures: scope all,
    others or target), pump (+power/+toughness and keywords until end of turn:
    scope all, others, self or target; power or toughness -1 means X),
    opponents_draw, and approach (Approach of the Second Sun).

    count, when set, replaces n with a rule the engine works out when the
    effect happens (see describe_amount). condition, when set, must hold."""

    kind: str
    n: int = 0
    n_hand: int = 0
    tapped: bool = False
    land: LandFilter | None = None
    types: frozenset[str] = frozenset()  # tutor: card types; tokens: creature types; pump: only these creature types
    dest: str = "hand"
    power: int = 0  # tokens and pump
    toughness: int = 0  # tokens and pump
    haste: bool = False  # tokens
    self_too: bool = False  # damage_each: "each player", so you lose the life too
    count: str = ""
    that: bool = False  # aimed at the player the trigger names ("that player", "defending player")
    counter: str = ""  # counters_self: the kind of counter ("+1/+1", "charge", "tower")
    scope: str = ""
    keywords: frozenset[str] = frozenset()  # tokens and pump: infect, double strike, lifelink, haste
    toxic: int = 0  # tokens and pump
    attacking: bool = False  # tokens that enter tapped and attacking
    poisonous: int = 0  # tokens: poison counters when one deals combat damage to a player
    lethal: bool = False  # tokens: a player one deals combat damage to loses the game
    condition: Condition | None = None

    def describe(self) -> str:
        text = self._describe()
        if self.counted and self.kind != "pump":  # the pump says it itself
            text += f", X being {describe_amount(self.n, self.count)}"
        if self.condition is not None:
            text += " if " + self.condition.describe()
        return text

    @property
    def counted(self) -> bool:
        """The amount is counted when it happens ("the number of creatures
        you control"), not a number, X paid or "that much"."""
        return self.count not in ("", "x", "that")

    def _amount(self) -> str:
        if self.counted:
            return "X"
        many = self.kind not in ("damage_each", "damage_one", "gain_life", "lose_life")
        return describe_amount(self.n, self.count, many)

    def _describe(self) -> str:
        k, a = self.kind, self._amount()
        one = "that player" if self.that else "one opponent"
        if k == "damage_each":
            return f"each {'player' if self.self_too else 'opponent'} loses {a} life"
        if k == "damage_one":
            return f"{one} loses {a} life"
        if k == "gain_life":
            return f"you gain {a} life"
        if k == "lose_life":
            return f"you lose {a} life"
        if k == "poison_each":
            return f"each opponent gets {a} poison counter{'s' if a != '1' else ''}"
        if k == "poison_one":
            return f"{one} gets {a} poison counter{'s' if a != '1' else ''}"
        if k == "proliferate":
            return "proliferates" + (f" {self.n} times" if self.n > 1 else "")
        if k == "mill_each":
            return f"each opponent mills {a}"
        if k == "mill_one":
            return f"{one} mills {a}"
        if k == "lose_game":
            return "each opponent loses the game" if self.scope == "each" else f"{one} loses the game"
        if k == "win_game":
            return "you win the game"
        if k == "opponents_draw":
            return f"each opponent draws {a}"
        if k == "approach":
            return "you win if another copy was cast this game, else it goes seventh from the top and you gain 7 life"
        if k == "tokens":
            kind = " ".join(sorted(self.types)).title() + " " if self.types else ""
            words = sorted(self.keywords | ({"haste"} if self.haste else set()))
            if self.toxic:
                words.append(f"toxic {self.toxic}")
            if self.poisonous:
                words.append(f"poisonous {self.poisonous}")
            if self.lethal:
                words.append("a player it hits loses the game")
            return (f"makes {a} {self.power}/{self.toughness} {kind}creature token{'s' if a != '1' else ''}"
                    + (" with " + ", ".join(words) if words else "") + (" tapped and attacking" if self.attacking else ""))
        if k == "counters_self":
            return f"puts {a} {self.counter} counter{'s' if a != '1' else ''} on itself"
        if k == "plus_counters":
            who = {"all": "each creature you control", "others": "each other creature you control"}.get(self.scope, "a creature")
            return f"puts {a} +1/+1 counter{'s' if a != '1' else ''} on {who}"
        if k == "pump":
            return self._describe_pump()
        return self._describe_other(k, a)

    def _describe_pump(self) -> str:
        who = {"all": "creatures you control", "others": "other creatures you control", "self": "it",
               "target": "your best creature"}.get(self.scope, self.scope)
        if self.types:
            who = who.replace("creatures", " or ".join(sorted(t.title() for t in self.types)))
        p = "X" if self.power < 0 else str(self.power)
        t = "X" if self.toughness < 0 else str(self.toughness)
        text = f"{who} get +{p}/+{t}" if (self.power or self.toughness) else f"{who} gain"
        words = sorted(self.keywords) + ([f"toxic {self.toxic}"] if self.toxic else [])
        if words:
            text += (" and gain " if (self.power or self.toughness) else " ") + ", ".join(words)
        text += " until end of turn"
        if self.counted and "X" in (p, t):
            text += f", X being {describe_amount(self.n, self.count)}"
        return text

    def _describe_other(self, k: str, a: str) -> str:
        if k == "draw":
            return f"draws {a}"
        if k == "discard":
            return f"then discards {self.n}"
        if k == "to_top":
            return f"then puts {self.n} back on top"
        if k == "land_search":
            parts = []
            if self.n:
                parts.append(f"{self.n} {self.land.describe()} to battlefield" + (" tapped" if self.tapped else ""))
            if self.n_hand:
                parts.append(f"{self.n_hand} to hand")
            return "land search: " + ", ".join(parts)
        if k == "tutor":
            what = " or ".join(sorted(self.types)) if self.types else "any card"
            return f"tutor ({what}) to {self.dest}"
        if k == "treasure":
            return f"makes {a} Treasure"
        if k == "extra_land_drops":
            return f"+{self.n} land drop each turn"
        if k == "land_from_hand":
            return f"puts {self.n} land from hand onto battlefield"
        return k


# Effects that move a game toward a win: abilities with one of these are
# worth mana and loyalty, and a sacrifice of the card itself.
KILL_KINDS = frozenset({"damage_each", "damage_one", "poison_each", "poison_one", "proliferate", "mill_each", "mill_one",
                        "lose_game", "win_game", "opponents_draw"})
# Effects that build toward a win or a bigger attack.
BUILD_KINDS = frozenset({"tokens", "counters_self", "plus_counters", "gain_life"})


@dataclass(frozen=True)
class Trigger:
    """A triggered ability of a permanent on the battlefield.

    event: upkeep, main, combat, main2, end (the start of that step or phase;
    whose turn: you, each or opponent), cast (you cast a spell), enters,
    attack (once when you attack), attacks (each attacking creature),
    combat_damage (each creature that deals combat damage to a player),
    combat_damage_group (once for each player your creatures damaged), dies,
    gain_life, opponent_loses_life, draw, opponent_draws, proliferate,
    counters (counters put on a permanent).

    source: self (this permanent is the one that attacks, dies and so on),
    equipped (the creature this is attached to), any (any permanent or spell
    of yours that matches `filter` and not `exclude`)."""

    event: str
    effects: tuple[Effect, ...]
    text: str  # the trigger's opening words, as the card says them
    source: str = "self"
    whose: str = "you"
    filter: frozenset[str] = frozenset()
    exclude: frozenset[str] = frozenset()
    another: bool = False
    nontoken: bool = False
    requires: frozenset[str] = frozenset()  # kinds the subject must all have ("kw:deathtouch")
    once: bool = False  # only once each turn
    counter: str = ""  # counters: only this kind of counter

    def describe(self) -> str:
        return f"{self.text}: " + ", ".join(e.describe() for e in self.effects)


@dataclass(frozen=True)
class Activated:
    """An activated ability other than a mana ability or equip. loyalty, for
    a planeswalker, is the change in loyalty (None for other abilities)."""

    effects: tuple[Effect, ...]
    text: str  # the cost, as the card says it
    cost: Cost | None = None
    tap: bool = False
    sacrifice: bool = False  # sacrifices this permanent
    bounce: bool = False  # returns this permanent to your hand
    life: int = 0  # life paid
    loyalty: int | None = None
    x: bool = False  # {X} in the cost, or a loyalty cost of -X
    once: bool = False  # only once each turn

    def describe(self) -> str:
        return f"{self.text}: " + ", ".join(e.describe() for e in self.effects)

    @property
    def kinds(self) -> frozenset[str]:
        return frozenset(e.kind for e in self.effects)


@dataclass(frozen=True)
class CostReduction:
    """While its permanent is on the battlefield, spells you cast that match
    cost `amount` less generic mana. Every filter set must match: colours
    (any of them), colourless, types (any of them), not_types (none of them),
    subtypes (any of them), and chosen_type (a creature of the type chosen as
    it enters: the deck's most common creature type)."""

    amount: int
    colours: int = 0
    colourless: bool = False
    types: frozenset[str] = frozenset()
    not_types: frozenset[str] = frozenset()
    subtypes: frozenset[str] = frozenset()
    chosen_type: bool = False

    def applies(self, types: frozenset[str], subtypes: frozenset[str], colours: int, chosen: str | None) -> bool:
        if self.colours and not colours & self.colours:
            return False
        if self.colourless and colours:
            return False
        if self.types and not types & self.types:
            return False
        if self.not_types & types:
            return False
        if self.subtypes and not subtypes & self.subtypes:
            return False
        return not self.chosen_type or (chosen is not None and chosen in subtypes)

    def describe(self) -> str:
        which = [COLOUR_NAMES[ch] for ch in letters_of(self.colours)] + (["colorless"] if self.colourless else [])
        which += ["non" + t for t in sorted(self.not_types)] + sorted(self.subtypes)
        if self.types:
            which.append(" and ".join(sorted(self.types)))
        chosen = " of the creature type chosen as it enters (the deck's most common)" if self.chosen_type else ""
        return f"your {' '.join(which) + ' ' if which else ''}spells{chosen} cost {{{self.amount}}} less"
