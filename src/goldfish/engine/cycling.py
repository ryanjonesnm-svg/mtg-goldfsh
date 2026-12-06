"""Cycling from hand (goldfish.cards.cycling).

Landcycling ("basic landcycling {1}"): a card is cycled for the land your
colours need most when your hand holds no land: at the start of the main
phase when no land can be played, and at the end of your turn with the mana
left (for the next land drop, as a player would at instant speed).

Cycling ("cycling {2}"): at the end of your turn, with the mana left, a card
you will not use is cycled for a card: a spare land (your land drop is used
and your lands, with the others in hand, cover the costliest castable spell
in hand, six at least), removal (held, never cast) or a card with no
castable cost. Treasures are kept, not spent on cycling."""

from __future__ import annotations

from goldfish.cards import roles
from goldfish.cards.model import LandFilter
from goldfish.cards.text import BASIC_TYPE_BITS

SPARE_LANDS = 6  # lands enough that another one in hand is spare, whatever the hand costs
SPARE_ROLES = (roles.REMOVAL, roles.UNCASTABLE)


class Cycling:
    """Cycling and landcycling from hand."""

    def _landcycle(self, need_drop: bool = True) -> bool:
        """Cycle a card for a land when the hand has none; True if one was.
        need_drop: only while a land drop is left this turn."""
        if not self.prep.any_cycling or (need_drop and self.land_drops_left <= 0):
            return False
        if any(self.prep.landish[c] for c in self.hand):
            return False
        for cid in dict.fromkeys(self.hand):
            entry = self.prep.cycling[cid]
            if entry is None or not entry[1]:
                continue
            cost, kind = entry
            filt = LandFilter(frozenset({kind}) if kind in BASIC_TYPE_BITS else frozenset(), basic_only=kind == "basic")
            target = self._best_land_in_library(filt)
            if target is None or not self.pay(cost, keep_treasure=True):
                continue
            self.discard(cid)
            self.library.remove(target)
            self.shuffle_library()
            self._to_hand(target)
            return True
        return False

    def _cycle_spares(self) -> None:
        """At the end of your turn: landcycle for the next land drop, then
        cycle the cards you will not use, while the mana lasts."""
        if not self.prep.any_cycling or self.kill_turn:
            return
        self._landcycle(need_drop=False)
        for cid in list(dict.fromkeys(self.hand)):
            entry = self.prep.cycling[cid]
            if entry is None or entry[1] or cid not in self.hand or not self._spare(cid):
                continue
            if self.pay(entry[0], keep_treasure=True):
                self.discard(cid)
                self.draw(1)

    def _spare(self, cid: int) -> bool:
        """A card you will not use (see the module docstring)."""
        if any(cid in cids for cids in self.prep.milestone_cids):
            return False
        if self.prep.landish[cid]:
            hand_lands = sum(1 for c in self.hand if self.prep.landish[c])
            need = max([SPARE_LANDS] + [self.cards[c].mana_value for c in self.hand
                                        if not self.prep.landish[c] and self.prep.castable[c]])
            return self.land_played and self.lands_on_battlefield() + hand_lands - 1 >= need
        return self.cards[cid].role in SPARE_ROLES
