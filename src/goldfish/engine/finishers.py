"""Finishers: cards a player holds for the turn they win.

A pump until end of turn (Overrun, Craterhoof Behemoth, Triumph of the
Hordes) is cast only when an attack with it would knock out more opponents
than an attack without it. An X spell whose X is damage, life loss, poison or
milling (Exsanguinate) is cast with every bit of mana for X, and only when
that X knocks out an opponent. The preview plays the attack out on copies of
the opponents, without triggers, so it never changes the game."""

from __future__ import annotations

from dataclasses import replace

from goldfish.cards.effect_model import Effect
from goldfish.engine.constants import POISON_TO_LOSE
from goldfish.engine.permanent import Permanent
from goldfish.mana.cost import Cost
from goldfish.mana.payment import can_cast, potential_mana


def with_x(cost: Cost, x: int) -> Cost:
    """The cost with each X paid as x."""
    return replace(cost, x=0, generic=cost.generic + x * cost.x, raw=f"{cost.raw} (X={x})")


class Finishers:
    """Holding pumps and X spells for the turn they win."""

    def _knockouts(self, extra_boosts=(), extra_attacker: Permanent | None = None) -> int:
        """Opponents out after an attack now (on copies of them)."""
        boosts = self._active_boosts() + list(extra_boosts)
        attackers = self._attackers(boosts)
        if extra_attacker is not None:
            power = self.power_of(extra_attacker, boosts)
            if power > 0:
                attackers = sorted(attackers + [(extra_attacker, power)], key=lambda a: -a[1])
        copies = [o.copy() for o in self.opponents]
        self._declare(attackers, boosts, copies, play_out=True)
        return sum(1 for o in copies if not o.alive)

    def _finisher_ready(self, cid: int, face: int) -> bool:
        if self.prep.x_finisher[cid]:
            return self._x_kills(cid, face)
        if self.combat_done:
            return False  # a pump after combat wins nothing
        c = self.cards[cid]
        entering = c.creature
        extra = []
        for e in c.effects:
            if e.kind == "pump":
                extra += self._pump_boosts(e, None, extra_creature=entering)
        attacker = Permanent(cid, sick=True) if entering and self.has_haste(cid) else None
        return self._knockouts(extra, attacker) > self._knockouts()

    # --- X ------------------------------------------------------------------------------

    def _max_x(self, cost: Cost, reduction: int = 0, keep_treasure: bool = False) -> int:
        """The largest X this cost can be paid with now (0 when not even X=1)."""
        srcs, _ = self.pool(keep_treasure)
        if not can_cast(with_x(cost, 1), srcs, self.floating, reduction):
            return 0
        lo, hi = 1, max(1, potential_mana(srcs, self.floating))
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if can_cast(with_x(cost, mid), srcs, self.floating, reduction):
                lo = mid
            else:
                hi = mid - 1
        return lo

    def _x_kills(self, cid: int, face: int) -> bool:
        """Whether this X spell, cast now with the most X, knocks out an opponent."""
        x = self._max_x(self.cards[cid].spells[face].cost, self.reduction(cid))
        if x < 1:
            return False
        copies = [o.copy() for o in self.opponents]
        for e in self.cards[cid].effects:
            if e.count == "x":
                _preview_effect(e, x, copies)
        return any(not o.alive for o in copies)


def _preview_effect(e: Effect, x: int, opponents) -> None:
    alive = [o for o in opponents if o.alive]
    if not alive:
        return
    if e.kind == "damage_each":
        for o in alive:
            o.lose_life(x)
    elif e.kind == "damage_one":
        min(alive, key=lambda o: o.life).lose_life(x)
    elif e.kind == "poison_each":
        for o in alive:
            o.add_poison(x)
    elif e.kind == "poison_one":
        min(alive, key=lambda o: POISON_TO_LOSE - o.poison).add_poison(x)
    elif e.kind in ("mill_each", "mill_one"):
        for o in (alive if e.kind == "mill_each" else [min(alive, key=lambda o: o.library)]):
            if o.library <= x:
                o.lose_game()
