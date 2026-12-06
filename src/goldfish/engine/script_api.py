"""The stable surface Tier 3 card scripts use (listed in Game's docstring)."""

from __future__ import annotations

from goldfish.engine.constants import BOARD_CAP
from goldfish.engine.permanent import TREASURE_KINDS, Permanent


class ScriptApi:
    """The stable surface Tier 3 card scripts use."""

    def add_cost_reduction(self, fn) -> None:
        self.reductions.append(fn)

    def _room_for_token(self) -> bool:
        """False once the battlefield holds BOARD_CAP permanents: the token
        is not made, and the game is marked so the report can say so."""
        if len(self.battlefield) < BOARD_CAP:
            return True
        self.board_capped = True
        return False

    def create_treasures(self, n: int) -> None:
        for _ in range(n * self._token_times(TREASURE_KINDS)):
            if not self._room_for_token():
                return
            perm = Permanent.treasure_token()
            self.battlefield.append(perm)
            self._fire("enters", subject=perm)

    def create_creature_tokens(self, n: int, power: int, kinds=(), haste: bool = False, keywords=frozenset(), toxic: int = 0,
                               attacking: bool = False, poisonous: int = 0, lethal: bool = False, mana=None,
                               toughness: int | None = None) -> list:
        """attacking: the tokens enter tapped and attacking (they join this
        turn's attack when made during combat). mana: the ManaProfile each
        makes (goldfish.engine.permanent.token_mana_profile). Token doublers
        multiply n (goldfish.engine.doubling). Returns the tokens made."""
        n *= self._token_times(frozenset({"creature"}) | frozenset(kinds))
        return self._make_creature_tokens(n, power, kinds, haste, keywords, toxic, attacking, poisonous, lethal, mana, toughness)

    def _make_creature_tokens(self, n: int, power: int, kinds=(), haste: bool = False, keywords=frozenset(), toxic: int = 0,
                              attacking: bool = False, poisonous: int = 0, lethal: bool = False, mana=None,
                              toughness: int | None = None) -> list:
        haste = haste or self._haste_granted()
        made = []
        for _ in range(n):
            if not self._room_for_token():
                break
            perm = Permanent.creature_token(power, frozenset(kinds), haste, frozenset(keywords), toxic, toughness)
            perm.poisonous, perm.lethal = poisonous, lethal
            if mana is not None:
                perm.mana, perm.sac_mana = mana, mana.sacrifice
            if attacking:
                perm.tapped = perm.attacking = True
            self._entering_counters(perm)
            self.battlefield.append(perm)
            made.append(perm)
            self._fire("enters", subject=perm)
        return made

    def add_counters(self, cid: int, n: int) -> None:
        perm = next((p for p in self.battlefield if p.cid == cid), None)
        if perm is not None:
            self._put_counters(perm, "+1/+1", n)

    def add_land_drops(self, n: int) -> None:
        self.extra_script_drops += n

    def battlefield_names(self):
        return [self.cards[p.cid].name for p in self.battlefield if p.cid >= 0]

    def hand_names(self):
        return [self.cards[c].name for c in self.hand]

    def graveyard_names(self):
        return [self.cards[c].name for c in self.graveyard]

    def lands_on_battlefield(self) -> int:
        return sum(1 for p in self.battlefield if p.is_land)

    def card(self, cid):
        return self.cards[cid]
