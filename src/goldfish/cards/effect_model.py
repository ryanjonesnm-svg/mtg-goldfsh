"""What card text does, as data: effects, the conditions on them, triggered
abilities and activated abilities. The readers that build these from oracle
text are effect_text.py, conditions.py, triggers.py and activated.py; the
engine carries them out."""

from __future__ import annotations

from dataclasses import dataclass

from goldfish.mana.colours import letters_of
from goldfish.mana.cost import Cost

COLOUR_NAMES = {"W": "white", "U": "blue", "B": "black", "R": "red", "G": "green"}
# Stands for "the chosen type" ("as this enters, choose a creature type") in a
# trigger's or bonus's types, until the deck is prepared (goldfish.engine.prepared).
CHOSEN_TYPE = "chosen:type"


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
    coalition (a land of each basic type and a creature of each colour),
    untapped (this permanent is untapped), paid (the optional cost before it
    was paid), control_none (no permanent of a type in `what`). Every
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
            "untapped": "it is untapped",
            "control_none": f"you control no {what}",
            "paid": "you paid",
        }
        return texts.get(k, k)


def _optional_text(e: Effect, a: str) -> str:
    if e.scope == "mana":
        return f"pays {e.cost.raw.upper() if e.cost else '?'} when the mana is there"
    if e.scope == "discard":
        return f"discards {a} (your least needed) when it can"
    what = " or ".join(sorted(e.types))
    if "land" in e.types:
        return f"sacrifices a {what} (a tapped land first)"
    return f"sacrifices a {what} token, never a card, when you have one"


def _copy_token_text(e: Effect, a: str) -> str:
    attached = "the enchanted artifact" if "artifact" in e.types else "the equipped creature"
    best = ("nonlegendary " if "nonlegendary" in e.types else "") + (" or ".join(sorted(e.types - {"nonlegendary"})) or "permanent")
    what = {"self": "itself", "that": "it", "equipped": attached}.get(e.scope, "your best " + best)
    many = "a token copy" if a == "1" else f"{a} token copies"
    extra = (", not legendary" if e.nonlegendary else "") + (", with haste" if e.haste else "") + (
        f", {'sacrificed' if e.until == 'sacrifice' else 'exiled'} at the next end step" if e.until else "")
    return f"makes {many} of {what}{extra}"


def describe_mana_mask(mask: int) -> str:
    """"any colour", "G", "C" or "R or G" for an add_mana colour mask."""
    if mask & 31 == 31:
        return "any colour"
    return " or ".join(letters_of(mask))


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
            "power_it": "its power", "power_that": "that creature's power",
            "half_library": "half their library", "opponents": "the opponents still in",
            **({count: f"enough to have {count[10:]} cards in hand"} if count.startswith("fill_hand:") else {}),
            "max_power": "the greatest power among your creatures",
            "total_power": "the total power of your creatures",
            "grave_types": "card types among cards in your graveyard",
            "discarded_most": "the most cards a player discarded (an opponent holds 7)"}.get(count, count)


@dataclass(frozen=True)
class Effect:
    """Something a card does: when it resolves or enters, when one of its
    triggers fires, or when one of its abilities is activated. extra_land_drops
    is static: it applies while the card is on the battlefield.

    kinds: draw, discard (scope "random": at random), to_top, discard_hand,
    shuffle_in (your hand, and your graveyard when scope is "hand_graveyard",
    into your library; scope "bottom": your hand on the bottom of it), scry
    and surveil (n cards; scry scope "reorder": put back in any order, and
    "reorder_shuffle": or shuffle), dig (look at the top n, take n_hand of them,
    -1 for any number, of `types` and `mana_value` or less, to `dest`; the
    rest to the bottom or, scope "graveyard", the graveyard), self_to_top (this
    permanent goes on top of your library), impulse (exile the
    top n; they may be played, or only cast when types is {"spell"}, for the
    window in dest: turn, next_turn or exiled), land_search, tutor, treasure,
    extra_land_drops, land_from_hand, and for winning the game damage_each
    (each opponent loses n life), damage_one (one opponent, or the player the
    trigger names when `that`), gain_life, lose_life (you lose n life),
    poison_each, poison_one, proliferate (n times), mill_each, mill_one,
    lose_game (one opponent, or each when scope is "each"), win_game, tokens
    (n creature tokens), counters_self (n `counter` counters on this
    permanent), plus_counters (+1/+1 counters on your creatures: scope all,
    others, attacking, attached (the creature this is on), that (the one the
    trigger names) or target), double_counters (+1/+1 counters, or with no
    `counter` every kind, doubled: scope self, all, attached, any (each of
    your permanents) or target), pump (+power/+toughness and keywords until end of turn:
    scope all, others, self or target; power or toughness -1 means X),
    opponents_draw, approach (Approach of the Second Sun), add_mana (n
    mana, each of any colour in the `mana` mask, for the rest of the turn),
    and optional_cost ("you may pay {1}. if you do, ...": the effects after it
    with the condition "paid" happen when it was paid; scope mana (`cost`),
    discard (n cards) or sacrifice (one of `types`)), copy_spell (a copy of the
    spell being cast, scope "that", or of every spell you control, scope
    "all"; a copy of a permanent spell enters as a token), copy_abilities
    (copies of your other triggered abilities waiting to resolve), and
    copy_token (n token copies of a permanent: scope "self", "that" (the one
    the trigger names), "equipped" or "target" (your best of `types`)),
    regrow (n cards, -1 for all, from your graveyard to `dest` (hand,
    battlefield or top), each fitting one of the phrases in `types` and of
    `mana_value` or less; scope "another": not this card, "attach": this
    Aura goes on the creature returned; haste, and `until` as for tokens,
    for what returns to the battlefield) and mill_self
    (the top n cards of your library into your graveyard).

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
    mana: int = 0  # add_mana and token_mana: the colours each mana may be (a colour mask)
    token_mana: str = ""  # tokens that make mana: "sacrifice" (Eldrazi Spawn: no {T}, so even while sick) or "tap" (a dork)
    mana_value: int = -1  # dig: only cards with mana value this or less
    cost: Cost | None = None  # optional_cost: the mana to pay
    nonlegendary: bool = False  # copy_token: "except it isn't legendary"
    until: str = ""  # tokens and copy_token: "sacrifice" or "exile" at the beginning of the next end step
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
        if k == "add_mana":
            return f"adds {a} mana ({describe_mana_mask(self.mana)})"
        if k == "approach":
            return "you win if another copy was cast this game, else it goes seventh from the top and you gain 7 life"
        if k == "tokens":
            colours = [c for c in ("white", "blue", "black", "red", "green") if c in self.types]
            names = sorted(self.types - {"white", "blue", "black", "red", "green", "colorless", "monocolored", "multicolored"})
            kind = " ".join(colours + [n.title() for n in names]) + " " if colours or names else ""
            words = sorted(self.keywords | ({"haste"} if self.haste else set()))
            if self.toxic:
                words.append(f"toxic {self.toxic}")
            if self.poisonous:
                words.append(f"poisonous {self.poisonous}")
            if self.lethal:
                words.append("a player it hits loses the game")
            mana = ""
            if self.token_mana:
                how = "sacrificed" if self.token_mana == "sacrifice" else "tapped"
                what = "one mana of any colour" if self.mana & 31 == 31 else "{" + letters_of(self.mana) + "}"
                mana = f" (each can be {how} for {what})"
            return (f"makes {a} {self.power}/{self.toughness} {kind}creature token{'s' if a != '1' else ''}"
                    + (" with " + ", ".join(words) if words else "") + (" tapped and attacking" if self.attacking else "") + mana)
        if k == "counters_self":
            on = "it (the permanent the trigger is about, else this one)" if self.scope == "it" else "itself"
            return f"puts {a} {self.counter} counter{'s' if a != '1' else ''} on {on}"
        if k == "plus_counters":
            who = {"all": "each creature you control", "others": "each other creature you control", "attached": "the creature it is on",
                   "that": "that creature", "attacking": "each attacking creature you control"}.get(self.scope, "a creature")
            if self.types:
                who = who.replace("creature", " or ".join(sorted(t.title() for t in self.types)) + " creature", 1)
            return f"puts {a} +1/+1 counter{'s' if a != '1' else ''} on {who}"
        if k == "double_counters":
            what = "+1/+1 counters" if self.counter else "counters of each kind"
            on = {"self": "itself", "all": "each creature you control", "attached": "the creature it is on",
                  "any": "each of your permanents"}.get(self.scope, "your permanent with the most")
            return f"doubles the {what} on {on}"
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

    def _describe_optional(self, a: str) -> str:
        return _optional_text(self, a)

    def _describe_other(self, k: str, a: str) -> str:  # noqa: PLR0911 (one branch per kind)
        if k == "optional_cost":
            return self._describe_optional(a)
        if k == "copy_spell":
            return "copies every spell you control" if self.scope == "all" else "copies that spell"
        if k == "copy_abilities":
            return "copies your other triggered abilities waiting to resolve"
        if k == "copy_token":
            return _copy_token_text(self, a)
        if k == "draw":
            return f"that player draws {a} (you on your turn)" if self.that else f"draws {a}"
        if k == "discard":
            return f"discards {a}" + (" at random" if self.scope == "random" else "")
        if k == "discard_hand":
            return "discards your hand"
        if k == "self_to_top":
            return "goes on top of your library"
        if k == "scry":
            if self.scope.startswith("reorder"):
                return f"looks at the top {a} and puts them back in the best order" + (
                    " (or shuffles)" if self.scope == "reorder_shuffle" else "")
            return f"scry {a}"
        if k == "surveil":
            return f"surveil {a}"
        if k == "dig":
            negs = sorted(t for t in self.types if t in ("noncreature", "nonland"))  # all of these, then any of the rest
            pos = " or ".join(sorted(t for t in self.types if t not in negs))
            what = ", ".join(negs + ([pos] if pos else [])) + " " if self.types else ""
            take = "any number of" if self.n_hand < 0 else str(self.n_hand)
            mv = f" with mana value {self.mana_value} or less" if self.mana_value >= 0 else ""
            dest = ("onto the battlefield" + (" tapped" if self.tapped else "")) if self.dest == "battlefield" else "into your hand"
            rest = "into your graveyard" if self.scope == "graveyard" else "on the bottom"
            return f"looks at the top {a}: puts {take} {what}card{'s' if self.n_hand != 1 else ''}{mv} {dest}, the rest {rest}"
        if k == "impulse":
            window = {"turn": "this turn", "next_turn": "until the end of your next turn", "exiled": "while they stay exiled"}
            verb = "cast" if "spell" in self.types else "play"
            return f"exiles the top {a}, which you may {verb} {window.get(self.dest, self.dest)}"
        if k == "shuffle_in":
            if self.scope == "bottom":
                return "puts your hand on the bottom of your library"
            return "shuffles your hand" + (" and graveyard" if self.scope == "hand_graveyard" else "") + " into your library"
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
        if k == "regrow":
            what = " or ".join(sorted(self.types)) + " " if self.types else ""
            many = "all" if self.n < 0 else str(self.n)
            mv = f" with mana value {self.mana_value} or less" if self.mana_value >= 0 else ""
            where = {"hand": "your hand", "top": "the top of your library"}.get(self.dest, "the battlefield")
            return (f"returns {many} {'other ' if self.scope == 'another' else ''}{what}card{'s' if self.n != 1 else ''}{mv} "
                    f"from your graveyard to {where}{' tapped' if self.tapped else ''}"
                    + (", with this attached to it" if self.scope == "attach" else "") + (" with haste" if self.haste else "")
                    + (f", {self.until}d at the next end step" if self.until else ""))
        if k == "mill_self":
            return f"mills you {a}"
        if k == "treasure":
            return f"makes {a} Treasure"
        if k == "extra_land_drops":
            return f"+{self.n} land drop each turn"
        if k == "extra_land_now":
            return f"+{self.n} land drop this turn"
        if k == "untap_lands":
            what = " or ".join(sorted(self.types)) if self.types else "land"
            return f"untaps all your {what}s" if self.n < 0 else f"untaps up to {self.n} {what}{'s' if self.n > 1 else ''}"
        if k == "land_from_hand":
            return f"puts {self.n} land from hand onto battlefield"
        return k


# Effects that move a game toward a win: abilities with one of these are
# worth mana and loyalty, and a sacrifice of the card itself.
KILL_KINDS = frozenset({"damage_each", "damage_one", "poison_each", "poison_one", "proliferate", "mill_each", "mill_one",
                        "lose_game", "win_game", "opponents_draw"})
# Effects that build toward a win or a bigger attack.
BUILD_KINDS = frozenset({"tokens", "counters_self", "plus_counters", "double_counters", "gain_life"})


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
    min_power: int = 0  # the subject's power must be at least this ("with power 4 or greater")
    max_power: int = -1  # or at most this ("with power 2 or less"); -1: no limit
    max_mv: int = -1  # its mana value at most this ("with mana value 3 or less"); -1: no limit
    min_mv: int = 0  # and at least this ("with mana value 7 or greater")
    token_only: bool = False  # "whenever one or more tokens you control enter"
    once: bool = False  # only once each turn
    counter: str = ""  # counters: only this kind of counter
    evolve: bool = False  # only if what entered has greater power or toughness than this creature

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
    remove: str = ""  # the kind of counter removed from it as part of the cost ("+1/+1", "gold")
    remove_n: int = 0  # and how many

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
    subtypes (any of them), chosen_type (a creature of the type chosen as
    it enters: the deck's most common creature type) and min_mv (its mana
    value at least this). first: only the first such spell you cast each
    turn (Conduit of Ruin)."""

    amount: int
    colours: int = 0
    colourless: bool = False
    types: frozenset[str] = frozenset()
    not_types: frozenset[str] = frozenset()
    subtypes: frozenset[str] = frozenset()
    chosen_type: bool = False
    min_mv: int = 0
    first: bool = False

    def applies(self, types: frozenset[str], subtypes: frozenset[str], colours: int, chosen: str | None,
                mana_value: float = 0) -> bool:
        if mana_value < self.min_mv:
            return False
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
        mv = f" with mana value {self.min_mv} or more" if self.min_mv else ""
        what = f"{' '.join(which) + ' ' if which else ''}spell"
        if self.first:
            return f"the first {what}{chosen}{mv} you cast each turn costs {{{self.amount}}} less"
        return f"your {what}s{chosen}{mv} cost {{{self.amount}}} less"
