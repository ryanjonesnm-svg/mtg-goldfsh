"""Milestones: what the simulation watches for, and the defaults."""

from __future__ import annotations

from dataclasses import dataclass, field

from goldfish.config.combo import ComboDetail
from goldfish.config.whole_range import parse_whole_range

MILESTONE_TYPES = ("cast", "mana_available", "all_on_battlefield", "any_on_battlefield", "some_on_battlefield", "count_type",
                   "combo")
# Types whose cards must be on the battlefield (so must be permanents).
BATTLEFIELD_TYPES = ("all_on_battlefield", "any_on_battlefield", "some_on_battlefield")
# Types that need a list of cards.
CARD_TYPES_NEEDED = ("cast", *BATTLEFIELD_TYPES)


def parse_target(value) -> tuple[int | None, int | None]:
    """(from, by) for a target turn: a whole number ("5", 5) or a range of
    whole numbers ("4-6", "4 to 6"). None or "" is no target; a range of
    one turn ("6-6") is that turn."""
    r = parse_whole_range(value, "a target turn")
    if r is None:
        return None, None
    lo, hi = r
    return (None, hi) if lo == hi else (lo, hi)


@dataclass
class Milestone:
    id: str
    label: str
    type: str
    cards: list[str] = field(default_factory=list)
    amount: int = 0
    card_type: str = ""
    count: int = 0
    target_turn: int | None = None  # the turn the player wants this by; judged by the deck check
    target_from: int | None = None  # with a range of target turns ("4-6"), its first turn; on track is judged by target_turn
    win: bool = False  # this is how the deck wins: its turn feeds the bracket speed estimate. Otherwise a step in the strategy
    # combo milestones (added by the deck check from Commander Spellbook data)
    mana_needed: str = ""  # mana to perform the combo from its starting zones, including casting hand pieces
    hand_pieces: list[str] = field(default_factory=list)  # pieces held in hand until the combo can go off
    combo: ComboDetail | None = None  # zones, card states and prerequisites; None for a hand-written combo
    auto: bool = False  # added by the tool, not the player
    url: str = ""

    @property
    def infinite(self) -> bool:
        return self.combo is not None and self.combo.infinite

    @property
    def target_text(self) -> str:
        """The target as the player wrote it: "T5", or "T4 to T6" for a range; "" with none."""
        if self.target_turn is None:
            return ""
        return f"T{self.target_from} to T{self.target_turn}" if self.target_from else f"T{self.target_turn}"

    def as_dict(self) -> dict:
        d = {"id": self.id, "label": self.label, "type": self.type, "target_turn": self.target_turn, "win": self.win}
        if self.target_from is not None:
            d["target_from"] = self.target_from
        if self.cards:
            d["cards"] = list(self.cards)
        if self.type == "mana_available":
            d["amount"] = self.amount
        if self.type == "some_on_battlefield":
            d["count"] = self.count
        if self.type == "count_type":
            d["card_type"], d["count"] = self.card_type, self.count
        if self.type == "combo":
            d["mana_needed"], d["hand_pieces"] = self.mana_needed, list(self.hand_pieces)
            if self.combo is not None:
                d["combo"] = self.combo.as_dict()
        if self.auto:
            d["auto"] = True
        if self.url:
            d["url"] = self.url
        return d

    def describe(self) -> str:
        if self.type == "cast":
            return "cast any of: " + ", ".join(self.cards)
        if self.type == "mana_available":
            return f"{self.amount}+ mana available at the start of a main phase"
        if self.type == "all_on_battlefield":
            return "all on battlefield: " + ", ".join(self.cards)
        if self.type == "any_on_battlefield":
            return "any on battlefield: " + ", ".join(self.cards)
        if self.type == "some_on_battlefield":
            return f"at least {self.count} of these on battlefield: " + ", ".join(self.cards)
        if self.type == "combo":
            where = "where Commander Spellbook says it starts" if self.combo else "on the battlefield or in hand"
            return (f"every piece {where}, with the mana to cast the rest and pay "
                    + (self.mana_needed or "nothing more") + ": " + " + ".join(self.cards))
        return f"{self.count}+ {self.card_type} permanents on battlefield"


def milestone_from_dict(d: dict) -> Milestone:
    if "id" not in d or "type" not in d:
        raise ValueError(f"milestone needs 'id' and 'type': {d}")
    try:
        start, by = parse_target(d.get("target_turn"))
    except ValueError as e:
        raise ValueError(f"milestone {d['id']}: {e}") from None
    if d.get("target_from") is not None:  # the range given as two fields
        start = int(d["target_from"]) if int(d["target_from"]) != by else None
    return Milestone(
        id=str(d["id"]),
        label=str(d.get("label", d["id"])),
        type=str(d["type"]),
        cards=[str(c) for c in d.get("cards", [])],
        amount=int(d.get("amount", 0)),
        card_type=str(d.get("card_type", d.get("of", ""))).lower(),
        count=int(d.get("count", 0)),
        target_turn=by,
        target_from=start,
        win=bool(d.get("win", False)),
        mana_needed=str(d.get("mana_needed", "") or ""),
        hand_pieces=[str(c) for c in d.get("hand_pieces", []) or []],
    )


def default_milestones(commander_names: list[str], commander_mv: float | None = None) -> list[Milestone]:
    """Used when the player has set no milestones. The target turns are a starting
    point ("on curve"), not a recommendation: the player should set their own."""
    out = []
    if commander_names:
        target = max(1, int(round(commander_mv))) if commander_mv is not None else None
        out.append(Milestone("commander", "Commander cast", "cast", cards=list(commander_names), target_turn=target))
    out.append(Milestone("four_mana", "Four mana available", "mana_available", amount=4, target_turn=4))
    out.append(Milestone("six_mana", "Six mana available", "mana_available", amount=6, target_turn=6))
    return out
