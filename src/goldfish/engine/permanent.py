"""A permanent on the battlefield."""

from __future__ import annotations

from goldfish.engine.constants import TOKEN_CID, TREASURE_CID
from goldfish.mana.colours import WUBRG
from goldfish.mana.sources import simple_source

TREASURE = simple_source(WUBRG, sacrifice=True)
TREASURE_KINDS = frozenset({"artifact", "treasure", "token"})
NO_KEYWORDS: frozenset[str] = frozenset()


class Permanent:
    """cid is the card's id, or TREASURE_CID or TOKEN_CID for a token. A
    creature token keeps its own power, haste, keywords, toxic and kinds
    (types and creature types); a card's come from the prepared deck.
    attached_to is the creature an Equipment or Aura is on. counters are
    +1/+1 counters; named holds other kinds (charge, tower, growth); loyalty
    is a planeswalker's. attacking marks a creature in this turn's attack."""

    __slots__ = ("cid", "tapped", "sick", "mana", "is_land", "face", "treasure", "counters", "power", "haste", "kinds",
                 "attached_to", "keywords", "toxic", "poisonous", "lethal", "named", "loyalty", "attacking")

    def __init__(self, cid, tapped=False, sick=False, mana=None, is_land=False, face=None, treasure=False):
        self.cid = cid
        self.tapped = tapped
        self.sick = sick
        self.mana = mana
        self.is_land = is_land
        self.face = face
        self.treasure = treasure
        self.counters = 0
        self.power = 0  # a creature token's printed power
        self.haste = False  # a creature token's haste
        self.kinds = TREASURE_KINDS if treasure else frozenset()  # a token's types and creature types
        self.attached_to: Permanent | None = None
        self.keywords = NO_KEYWORDS  # a creature token's infect, double strike, lifelink
        self.toxic = 0  # a creature token's toxic
        self.poisonous = 0  # a creature token's poison counters on combat damage to a player
        self.lethal = False  # a creature token whose combat damage to a player makes them lose
        self.named: dict[str, int] | None = None
        self.loyalty = 0
        self.attacking = False

    @property
    def token(self) -> bool:
        return self.cid < 0

    def add_named(self, counter: str, n: int) -> None:
        if self.named is None:
            self.named = {}
        self.named[counter] = self.named.get(counter, 0) + n

    def named_count(self, counter: str) -> int:
        return self.named.get(counter, 0) if self.named else 0

    @classmethod
    def treasure_token(cls) -> Permanent:
        return cls(TREASURE_CID, mana=TREASURE, treasure=True)

    @classmethod
    def creature_token(cls, power: int, kinds: frozenset[str], haste: bool, keywords: frozenset[str] = NO_KEYWORDS,
                       toxic: int = 0) -> Permanent:
        perm = cls(TOKEN_CID, sick=not haste)
        perm.power, perm.haste = power, haste
        perm.kinds = frozenset({"creature", "token"}) | kinds
        perm.keywords, perm.toxic = keywords, toxic
        return perm
