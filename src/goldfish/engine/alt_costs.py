"""Paying part of a spell's generic cost another way: delve exiles cards from
your graveyard, convoke taps creatures, improvise taps artifacts, and
affinity makes the spell cheaper for each permanent of a type
(goldfish.cards.alt_costs).

Convoke and improvise count only permanents that could not pay mana
otherwise (a summoning sick creature, an artifact or creature without a mana
ability), so a mana dork is never counted twice. Delve uses as many cards as
it can (the graveyard is free to spend); convoke and improvise use as few
permanents as the payment needs, summoning sick creatures first, so the rest
can still attack."""

from __future__ import annotations

from goldfish.engine.permanent import Permanent


class AltCosts:
    """Delve, convoke, improvise and affinity."""

    def affinity(self, cid) -> int:
        what = self.prep.affinity[cid]
        return self._count_control(frozenset({what})) if what else 0

    def alt_helpers(self, cid) -> list:
        """What could pay {1} each for this spell: graveyard cards for delve,
        permanents to tap for convoke and improvise (best to use first)."""
        how = self.prep.alt_pay[cid]
        if not how:
            return []
        if how == "delve":
            return [c for c in self.graveyard if c != cid]
        if how == "convoke":
            out = [p for p in self.battlefield if not p.tapped and self.is_creature(p) and (p.sick or p.mana is None)]
            boosts = self._active_boosts()
            return sorted(out, key=lambda p: (not p.sick, self.power_of(p, boosts)))
        return [p for p in self.battlefield if not p.tapped and p.mana is None and "artifact" in self._kinds_of(p)]

    def use_alt_helpers(self, cid, k: int) -> None:
        """Spend k of the spell's helpers."""
        helpers = self.alt_helpers(cid)[:k]
        if self.prep.alt_pay[cid] == "delve":
            for c in helpers:
                self.graveyard.remove(c)
                self.exile.append(c)
            return
        for p in helpers:
            if isinstance(p, Permanent):
                p.tapped = True
