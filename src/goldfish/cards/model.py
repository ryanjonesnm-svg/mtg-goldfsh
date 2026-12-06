"""The simulator's card model: faces, combat stats and the card itself. What
card text does (effects, triggers, abilities) is in effect_model.py."""

from __future__ import annotations

from dataclasses import dataclass, field

from goldfish.cards.board_mana import BoardMana, ManaBonus, ManaGrant, SacOutlet
from goldfish.cards.copies import Clone
from goldfish.cards.cost_reduction import SelfReduction
from goldfish.cards.counters import CounterReplacement, EntryCounters, RiotGrant
from goldfish.cards.doubling import TokenDoubler, TriggerDoubler
from goldfish.cards.effect_model import (
    CHOSEN_TYPE,
    Activated,
    Condition,
    CostReduction,
    Effect,
    LandFilter,
    Trigger,
    describe_amount,
)
from goldfish.cards.graveyard import GraveAbility, GraveCast
from goldfish.cards.roles import OTHER, UNMATCHED
from goldfish.mana.cost import Cost
from goldfish.mana.sources import ManaProfile, describe_profile

__all__ = ["Activated", "Body", "Boost", "CardModel", "Condition", "Effect", "LandFace", "LandFilter", "SpellFace", "Trigger",
           "land_colours", "unmatched_model"]

COMBAT_KEYWORDS = ("infect", "double strike", "lifelink", "haste")


# Colour words a bonus may name (they are matched against a card's colours).
COLOUR_KINDS = frozenset({"white", "blue", "black", "red", "green", "colorless", "monocolored", "multicolored"})

@dataclass(frozen=True)
class Boost:
    """A power and toughness bonus, and combat keywords it grants.

    scope: "all" (creatures you control), "others" (other creatures you
    control), "tokens" (creature tokens you control), "equipped" or
    "enchanted" (the creature it is attached to), and for a bonus until end of
    turn "self" (the one creature it was given to). subtypes, when set, limits
    it to creatures of those types (Elves). equip is the equip cost. keywords
    are from COMBAT_KEYWORDS; toxic and poisonous add those amounts."""

    power: int
    toughness: int
    scope: str
    subtypes: frozenset[str] = frozenset()
    equip: Cost | None = None
    keywords: frozenset[str] = frozenset()
    toxic: int = 0
    poisonous: int = 0

    def describe(self) -> str:
        who = {"all": "creatures you control", "others": "other creatures you control", "tokens": "creature tokens you control",
               "equipped": "the equipped creature", "enchanted": "the enchanted creature", "self": "it"}[self.scope]
        if self.subtypes == {CHOSEN_TYPE}:
            who += " of the type chosen as it enters (the deck's most common creature type)"
        elif self.subtypes and self.subtypes <= COLOUR_KINDS:
            who = who.replace("creatures", " or ".join(sorted(self.subtypes)) + " creatures")
        elif self.subtypes:
            who = who.replace("creatures", " or ".join(sorted(t.title() for t in self.subtypes)))
        one = self.scope in ("equipped", "enchanted", "self")
        parts = []
        if self.power or self.toughness:
            parts.append(f"{'gets' if one else 'get'} {self.power:+d}/{self.toughness:+d}")
        words = sorted(self.keywords) + ([f"toxic {self.toxic}"] if self.toxic else []) + (
            [f"poisonous {self.poisonous}"] if self.poisonous else [])
        if words:
            parts.append(("has " if one else "have ") + ", ".join(words))
        text = f"{who} " + " and ".join(parts) if parts else "equipped to your best creature"
        if self.equip is not None:
            text += f" (equip {self.equip.raw}, paid from mana left after casting)"
        return text


@dataclass(frozen=True)
class Body:
    """A creature's fighting stats. power is None when printed as * and no
    rule for it was read; power_rule counts something instead ("lands",
    "creatures", "artifacts", "hand", "graveyard" or "graveyard_creatures")."""

    power: int | None
    toughness: int | None
    power_rule: str = ""
    haste: bool = False
    double_strike: bool = False
    infect: bool = False
    toxic: int = 0
    lifelink: bool = False
    defender: bool = False
    etb_counters: int = 0  # +1/+1 counters it enters with
    poisonous: int = 0
    etb_counters_rule: str = ""  # or X of them: "x" (the X paid) or a count rule (goldfish.cards.amounts)

    def describe(self) -> str:
        p = "*" if self.power is None and not self.power_rule else (f"*({self.power_rule})" if self.power_rule else str(self.power))
        t = "*" if self.toughness is None else str(self.toughness)
        words = [w for w, on in (("haste", self.haste), ("double strike", self.double_strike), ("infect", self.infect),
                                 ("lifelink", self.lifelink)) if on]
        if self.toxic:
            words.append(f"toxic {self.toxic}")
        if self.poisonous:
            words.append(f"poisonous {self.poisonous}")
        text = f"{p}/{t}" + (" " + ", ".join(words) if words else "")
        if self.etb_counters:
            text += f", enters with {self.etb_counters} +1/+1 counter{'s' if self.etb_counters > 1 else ''}"
        if self.etb_counters_rule:
            text += f", enters with {describe_amount(0, self.etb_counters_rule, True)} +1/+1 counters"
        if self.defender:
            return text + ", defender: never attacks"
        return "attacks as a " + text


@dataclass
class LandFace:
    name: str
    mana: ManaProfile | None
    etb: tuple  # ("untapped",) ("tapped",) or (condition, arg)
    fetch: tuple | None  # (LandFilter, tapped)
    bounce: bool
    subtypes: frozenset[str]
    basic: bool
    notes: list[str] = field(default_factory=list)
    board_mana: tuple[BoardMana, ...] = ()  # mana abilities worked out from the board (Gaea's Cradle, Cavern of Souls)
    grants: tuple[ManaGrant, ...] = ()  # mana abilities it gives your lands (Urborg)
    fetch_untap: int = 0  # the fetched land untaps if you then control this many lands (Fabled Passage)
    effects: tuple[Effect, ...] = ()  # what it does as it enters ("when it enters, scry 1")

    def describe(self) -> str:
        if self.fetch:
            filt, tapped = self.fetch
            text = f"fetches a {filt.describe()}" + (" (tapped)" if tapped else "")
            if self.fetch_untap:
                text += f", untapped once you control {self.fetch_untap} lands"
        elif self.mana is None and self.board_mana:
            text = "; ".join(b.describe() for b in self.board_mana)
        elif self.mana is None and self.grants:
            text = "taps only for what it gives your lands, itself included"
        else:
            text = "taps for " + describe_profile(self.mana)
            if self.board_mana:
                text += "; " + "; ".join(b.describe() for b in self.board_mana)
        for g in self.grants:
            text += "; " + g.describe()
        etb = self.etb[0]
        if etb == "tapped":
            text += ", enters tapped"
        elif etb != "untapped":
            text += f", enters tapped unless {_describe_condition(self.etb)}"
        if self.bounce:
            text += ", returns a land to hand"
        if self.effects:
            text += "; as it enters: " + ", ".join(e.describe() for e in self.effects)
        return text


@dataclass
class SpellFace:
    name: str
    cost: Cost | None
    type_line: str


@dataclass
class CardModel:
    name: str
    layout: str
    type_line: str
    mana_value: float
    colours: int
    identity: int
    legal_commander: str
    types: frozenset[str]  # lower case card types and supertypes of the front face
    subtypes: frozenset[str] = frozenset()  # lower case subtypes of the front face (elf, equipment, aura)
    keywords: frozenset[str] = frozenset()  # lower case keyword abilities (Scryfall's list: deathtouch, flying)
    is_land: bool = False
    is_mdfc_land: bool = False
    lands: list[LandFace] = field(default_factory=list)
    spells: list[SpellFace] = field(default_factory=list)
    permanent: bool = False
    creature: bool = False
    legendary: bool = False
    role: str = OTHER
    effects: tuple[Effect, ...] = ()
    mana: ManaProfile | None = None  # nonland permanent mana source
    board_mana: tuple[BoardMana, ...] = ()  # its mana abilities worked out from the board (Elvish Archdruid, Mox Opal)
    mana_grants: tuple[ManaGrant, ...] = ()  # mana abilities it gives others (Chromatic Lantern, Urborg)
    mana_bonuses: tuple[ManaBonus, ...] = ()  # extra mana when something is tapped (Wild Growth, Mana Reflection)
    sac_outlets: tuple[SacOutlet, ...] = ()  # mana for sacrificing a token (Ashnod's Altar)
    hand_mana: tuple[int, ...] = ()  # exiled from your hand for this mana, and never cast (Simian Spirit Guide)
    imprint_mana: bool = False  # exiles a card from your hand as it enters and taps for its colours (Chrome Mox)
    discard_land: bool = False  # enters only by discarding a land card from your hand (Mox Diamond)
    self_reduction: SelfReduction | None = None  # its own spell costs less (The Great Henge, Ghalta)
    no_untap: bool = False  # does not untap in your untap step (Mana Vault)
    enchant_land: frozenset[str] | None = None  # an Aura on a land: the land types it needs (empty: any land)
    etb_tapped: bool = False
    ritual: tuple[int, ...] = ()
    body: Body | None = None  # creatures: power, toughness and combat keywords
    boosts: tuple[Boost, ...] = ()  # anthems, equipment and auras
    grants_haste: bool = False  # "creatures you control have haste"
    cost_reductions: tuple[CostReduction, ...] = ()  # "red spells you cast cost {1} less to cast", while it is out
    alt_pay: str = ""  # "delve", "convoke" or "improvise": pays {1} of the generic cost per card or permanent
    affinity: str = ""  # "affinity for artifacts": the type counted
    sac_cost: frozenset[str] = frozenset()  # "as an additional cost to cast it, sacrifice a creature or artifact": those types
    discard_cost: int = 0  # "as an additional cost to cast it, discard a card": how many
    play_from: frozenset[str] = frozenset()  # cards you may play from elsewhere while it is out (goldfish.cards.play_from)
    cycling: tuple[Cost, str] | None = None  # (cost, kind): cycling or landcycling from hand (goldfish.cards.cycling)
    trigger_doublers: tuple[TriggerDoubler, ...] = ()  # Panharmonicon, Roaming Throne (goldfish.cards.doubling)
    token_doublers: tuple[TokenDoubler, ...] = ()  # Doubling Season, Parallel Lives
    counter_replacements: tuple[CounterReplacement, ...] = ()  # Hardened Scales, Doubling Season (goldfish.cards.counters)
    entry_counters: tuple[EntryCounters, ...] = ()  # "each other creature you control enters with an additional +1/+1 counter"
    riot_grants: tuple[RiotGrant, ...] = ()  # "nontoken creatures you control have riot"
    is_chosen_type: bool = False  # "it is the chosen type in addition to its other types"
    etb_named: tuple[tuple[str, int], ...] = ()  # other counters it enters with: (kind, how many) ("three wish counters")
    grave_cast: GraveCast | None = None  # flashback, jump-start, retrace, escape (goldfish.cards.graveyard)
    grave_abilities: tuple[GraveAbility, ...] = ()  # unearth, embalm, eternalize, encore
    clone: Clone | None = None  # enters as a copy of one of your permanents (goldfish.cards.copies)
    triggers: tuple[Trigger, ...] = ()  # triggered abilities other than its own entering (those are in effects)
    activated: tuple[Activated, ...] = ()  # activated abilities other than mana abilities and equip
    loyalty: int = 0  # a planeswalker's starting loyalty
    draw_win: bool = False  # drawing from an empty library wins (Laboratory Maniac)
    finisher: bool = False  # held until casting it makes an attack knock out more opponents, or its X kills
    x_sink: bool = False  # its X does something other than kill: cast after your other spells, with all the mana left
    needs_creature: bool = False  # an Aura that enchants a creature: cast only with a creature to put it on
    tier: int = 1
    behaviour: str = ""
    notes: list[str] = field(default_factory=list)
    script: str | None = None  # path of a Tier 3 script
    oracle: str = ""
    full_text: str = ""  # rules text of every face, for the bracket checks
    game_changer: bool = False  # on Wizards' Game Changers list (Scryfall's flag)
    oracle_id: str = ""
    singleton_exempt: bool = False
    max_copies: int | None = None
    commander_eligible: bool = False

    @property
    def cost(self) -> Cost | None:
        return self.spells[0].cost if self.spells else None


def _describe_condition(etb: tuple) -> str:
    kind = etb[0]
    if kind == "min_other_lands":
        return f"you control {etb[1]} or more other lands"
    if kind == "max_other_lands":
        return f"you control {etb[1]} or fewer other lands"
    if kind == "min_basic_lands":
        return f"you control {etb[1]} or more basic lands"
    if kind == "control_type":
        return "you control a " + " or ".join(sorted(t.title() for t in etb[1]))
    if kind == "min_type":
        return f"you control {etb[1][0]} or more other " + " or ".join(sorted(t.title() for t in etb[1][1])) + "s"
    if kind == "reveal_type":
        return "you reveal a " + " or ".join(sorted(t.title() for t in etb[1])) + " from hand"
    if kind == "opponents":
        return f"you have {etb[1]} or more opponents"
    if kind == "legendary_creature":
        return "you control a legendary creature"
    return kind


def unmatched_model(name: str) -> CardModel:
    return CardModel(
        name=name,
        layout="unmatched",
        type_line="?",
        mana_value=0.0,
        colours=0,
        identity=0,
        legal_commander="unknown",
        types=frozenset(),
        role=UNMATCHED,
        tier=0,
        behaviour="UNMATCHED: occupies a library slot, never cast, not a land",
        notes=["name not found in Scryfall data"],
    )


def land_colours(model: CardModel) -> int:
    m = 0
    for lf in model.lands:
        if lf.mana is not None:
            m |= lf.mana.all_mask
    return m
