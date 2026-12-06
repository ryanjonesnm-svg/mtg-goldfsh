"""Checking a card's conditions ("if you control twenty or more artifacts")
and working out counted amounts ("the number of creatures you control")."""

from __future__ import annotations

from goldfish.cards.effect_model import Condition
from goldfish.cards.text import BASIC_TYPE_BITS
from goldfish.config.settings import STARTING_LIFE
from goldfish.engine.constants import OPPONENT_HAND
from goldfish.engine.permanent import Permanent
from goldfish.mana.colours import LETTER_BIT, WUBRG

CARD_TYPES = frozenset({"artifact", "battle", "creature", "enchantment", "instant", "kindred", "land", "planeswalker", "sorcery"})


class Conditions:
    """Conditions and counted amounts."""

    def _condition_met(self, cond: Condition, source: Permanent | None) -> bool:
        if not self._one_met(cond, source):
            return False
        return all(self._one_met(c, source) for c in cond.also)

    def _one_met(self, cond: Condition, source: Permanent | None) -> bool:  # noqa: PLR0911 (one branch per kind)
        k, n = cond.kind, cond.n
        if k == "control":
            return self._count_control(cond.what, cond.distinct) >= n
        if k == "control_none":
            return self._count_control(cond.what) == 0
        if k == "named":
            return source is not None and sum(1 for p in self.battlefield if p.cid == source.cid) >= n
        if k == "life":
            return self.life >= n
        if k == "paid":
            return self.optional_paid
        if k == "untapped":
            return source is not None and not source.tapped
        if k == "life_exact":
            return self.life == n
        if k == "life_start":
            return self.life >= STARTING_LIFE
        if k == "graveyard":
            return sum(1 for c in self.graveyard if "creature" not in cond.what or self.cards[c].creature) >= n
        if k == "creature_power":
            boosts = self._active_boosts()
            return any(self.power_of(p, boosts) >= n for p in self._creatures())
        if k == "counters":
            return source is not None and (source.counters if cond.counter == "+1/+1" else source.named_count(cond.counter)) >= n
        if k == "hand_exact":
            return len(self.hand) == n
        if k == "library_empty":
            return not self.library
        if k == "library_at_least":
            return len(self.library) >= n
        if k == "poison":
            return any(o.poison >= n for o in self.opponents if o.alive)
        if k == "devotion_library":
            return self._devotion(cond.colour) >= len(self.library)
        if k == "barren":
            return not self.hand and all(p is source for p in self.battlefield)
        if k == "colours_among":
            return self._colours_among().bit_count() >= n
        if k == "card_types_among":
            return len(self._card_types_among()) >= n
        if k == "coalition":
            return self._coalition()
        raise ValueError(f"unknown condition {k!r}")

    # --- counting -----------------------------------------------------------------------

    def _kinds_of(self, p: Permanent) -> frozenset[str]:
        kinds = p.kinds if p.cid < 0 else self.prep.kinds[p.cid]
        return kinds | {"land"} if p.is_land else kinds

    def _count_control(self, what: frozenset[str], distinct: bool = False) -> int:
        """Your permanents with a type in `what` ("permanent" counts all). With
        distinct, cards of different names only (tokens share a name)."""
        if distinct:
            return len({p.cid for p in self.battlefield if p.cid >= 0 and ("permanent" in what or self._kinds_of(p) & what)})
        return sum(1 for p in self.battlefield if "permanent" in what or self._kinds_of(p) & what)

    def _devotion(self, colour: int) -> int:
        """Coloured mana symbols of that colour among your permanents' costs."""
        return sum(self.prep.devotion[p.cid].get(colour, 0) for p in self.battlefield if p.cid >= 0)

    def _colours_among(self) -> int:
        mask = 0
        for p in self.battlefield:
            if p.cid >= 0:
                mask |= self.cards[p.cid].colours
        return mask & WUBRG

    def _card_types_among(self) -> set[str]:
        types: set[str] = set()
        for p in self.battlefield:
            types |= self._kinds_of(p) & CARD_TYPES
        for c in self.graveyard:
            types |= self.prep.kinds[c] & CARD_TYPES
        return types

    def _coalition(self) -> bool:
        basics = set()
        colours = 0
        for p in self.battlefield:
            if p.is_land and p.face is not None:
                basics |= p.face.subtypes & set(BASIC_TYPE_BITS)
            elif p.cid >= 0 and self.cards[p.cid].creature:
                colours |= self.cards[p.cid].colours
        return len(basics) == 5 and colours & WUBRG == WUBRG

    def _amount(self, n: int, count: str, ctx, opponent=None) -> int:
        """An effect's amount: n, or what its count rule gives now."""
        if not count:
            return n
        if "*" in count:  # "two for each elf you control"
            k, rule = count.split("*", 1)
            return int(k) * self._amount(0, rule, ctx, opponent)
        if count.startswith("counters_self:"):
            source = ctx.source if ctx is not None else None
            if source is None:
                return 0
            kind = count[14:]
            return source.counters if kind == "+1/+1" else source.named_count(kind)
        if count == "opponents":
            return sum(1 for o in self.opponents if o.alive)
        if count == "that":
            return ctx.amount if ctx is not None else 0
        if count == "x":
            return self.x_paid
        if count.startswith("control:"):
            return self._count_control(frozenset({count[8:]}))
        if count.startswith("devotion:"):
            return self._devotion(LETTER_BIT[count[9:].upper()])
        if count == "hand":
            return len(self.hand)
        if count == "graveyard":
            return len(self.graveyard)
        if count == "graveyard:creature":
            return sum(1 for c in self.graveyard if self.cards[c].creature)
        if count in ("power_self", "power_it", "power_that"):
            # power_it and power_that: the creature the trigger is about (one
            # that died or entered); power_it falls back to this card.
            subject = ctx.subject if ctx is not None and isinstance(ctx.subject, Permanent) else None
            source = ctx.source if ctx is not None else None
            p = source if count == "power_self" else subject or (source if count == "power_it" else None)
            return self.power_of(p) if p is not None else 0
        if count == "max_power":
            return max((self.power_of(p) for p in self._creatures()), default=0)
        if count == "total_power":
            return sum(max(0, self.power_of(p)) for p in self._creatures())
        if count == "grave_types":  # Emrakul, the Promised End
            return len(set().union(*(self.cards[c].types for c in self.graveyard)) & CARD_TYPES) if self.graveyard else 0
        if count.startswith("fill_hand:"):  # "draw cards equal to the difference" (Kozilek)
            return max(0, int(count[10:]) - len(self.hand))
        if count == "half_library":
            return opponent.library // 2 if opponent is not None else 0
        if count == "discarded_most":  # Windfall: ctx.amount is what you discarded
            mine = ctx.amount if ctx is not None else 0
            return max(mine, OPPONENT_HAND if any(o.alive for o in self.opponents) else 0)
        raise ValueError(f"unknown amount rule {count!r}")
