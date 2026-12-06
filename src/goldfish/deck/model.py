"""A loaded deck and the warnings found while loading it."""

from __future__ import annotations

from dataclasses import dataclass, field

from goldfish.cards.model import CardModel

DECK_SIZE = 100


@dataclass
class Warning_:
    kind: str  # legality, unmatched, commander, data
    message: str

    def as_dict(self):
        return {"kind": self.kind, "message": self.message}


@dataclass
class Deck:
    name: str
    cards: list[CardModel]  # unique card table; index is the card id (cid)
    library: list[int]  # one cid per library slot
    commanders: list[int]  # cids in the command zone
    identity: int
    warnings: list[Warning_] = field(default_factory=list)
    unmatched: list[dict] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)  # name -> copies in the 100

    def cid(self, name: str) -> int | None:
        for i, c in enumerate(self.cards):
            if c.name == name:
                return i
        return None

    @property
    def legality_problems(self) -> list[Warning_]:
        return [w for w in self.warnings if w.kind == "legality"]
