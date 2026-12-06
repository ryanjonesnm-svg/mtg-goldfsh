"""What a two-card combo needs, beyond its two cards, before the simulation
counts it as ready.

goldfish.combos builds these from Commander Spellbook's data, and the engine
(goldfish.engine.combo_ready) checks them every main phase. Everything here is
plain data, so a milestone carrying it can be written to a report as is."""

from __future__ import annotations

from dataclasses import dataclass, field

ZONE_NAMES = {"H": "hand", "B": "battlefield", "C": "command zone", "G": "graveyard", "E": "exile", "L": "library"}

# Every requirement the engine checks, and what it means.
REQUIREMENT_KINDS = {
    "unsick": "the card is on the battlefield and can tap or attack this turn (no summoning sickness, or haste)",
    "commander_unsick": "a commander is on the battlefield without summoning sickness",
    "power": "the card has power n or greater",
    "counters": "the card has at least n +1/+1 counters",
    "untapped": "the card is untapped, and is not tapped to pay for the combo",
    "control": "you control at least n permanents of one of the types or subtypes in `what`"
               " (with `extra`, not counting the combo's own cards)",
    "creature_power": "you control a creature with power n or greater",
    "attacker": "you control a creature that can attack this turn",
    "creature_mana": "you control at least n untapped creatures without summoning sickness, to tap for mana",
    "life": "your life total is at least n",
    "life_vs_opponent": "your life total is at least the lowest opponent's",
    "more_life": "your life total is higher than the lowest opponent's",
    "highest_life": "your life total is at least every opponent's",
    "opponents": "at least n opponents are still in the game",
    "hand": "at least n cards in hand besides the combo's own (of a type in `what`, when set)",
    "land_in_hand": "a land card in hand",
    "library": "your library is not empty",
    "land_drop": "you can still play a land this turn",
}


@dataclass(frozen=True)
class ComboPiece:
    """One card of a combo: where it may start, and the state it must be in."""

    name: str
    zones: str = "BH"  # where the piece may be when the combo starts: letters of ZONE_NAMES
    state: str = ""  # Commander Spellbook's card state, shown to the player as written
    exiled_by: str = ""  # the other piece that exiles this one from hand (Isochron Scepter), if any

    def where(self) -> str:
        return ", ".join(ZONE_NAMES.get(z, z) for z in self.zones)

    def as_dict(self) -> dict:
        d = {"name": self.name, "zones": self.zones, "where": self.where()}
        if self.state:
            d["state"] = self.state
        if self.exiled_by:
            d["exiled_by"] = self.exiled_by
        return d


@dataclass(frozen=True)
class Requirement:
    """A condition the engine checks. kind is a key of REQUIREMENT_KINDS."""

    kind: str
    card: str = ""  # the piece it is about (unsick, power, counters, untapped)
    n: int = 0
    what: tuple[str, ...] = ()  # types or subtypes, singular and lower case (control)
    extra: bool = False  # control: the combo's own cards do not count
    text: str = ""  # the Spellbook sentence or card state it came from

    def as_dict(self) -> dict:
        d: dict = {"kind": self.kind, "text": self.text}
        if self.card:
            d["card"] = self.card
        if self.n:
            d["n"] = self.n
        if self.what:
            d["what"] = list(self.what)
        if self.extra:
            d["extra"] = True
        return d


@dataclass
class ComboDetail:
    """Everything about a combo milestone beyond its cards and mana."""

    infinite: bool = False
    pieces: list[ComboPiece] = field(default_factory=list)
    requirements: list[Requirement] = field(default_factory=list)  # checked by the simulation
    assumed: list[str] = field(default_factory=list)  # true in a goldfish (nobody blocks), so not checked
    unmodelled: list[str] = field(default_factory=list)  # not simulated, so assumed met

    @property
    def checked(self) -> list[str]:
        return [r.text for r in self.requirements]

    def as_dict(self) -> dict:
        return {
            "infinite": self.infinite,
            "pieces": [p.as_dict() for p in self.pieces],
            "requirements": [r.as_dict() for r in self.requirements],
            "assumed": list(self.assumed),
            "unmodelled": list(self.unmodelled),
        }
