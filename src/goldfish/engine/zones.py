"""Moving cards between zones: the graveyard, discarding, and leaving the battlefield.

Exile holds only what an effect puts there; nothing in the engine exiles your
own cards yet, so it stays empty unless a card script adds to it. A commander
that would go to the graveyard goes back to the command zone."""

from __future__ import annotations

from goldfish.engine.permanent import Permanent


class Zones:
    """Moving cards between zones."""

    def to_graveyard(self, cid: int) -> None:
        if cid < 0:
            return  # a token ceases to exist
        if cid in self.prep.commanders:
            self.command_zone.append(cid)
        else:
            self.graveyard.append(cid)

    def discard(self, cid: int) -> None:
        self.hand.remove(cid)
        self.to_graveyard(cid)

    def return_to_hand(self, perm: Permanent) -> None:
        self.battlefield.remove(perm)
        for p in self.battlefield:
            if p.attached_to is perm:
                p.attached_to = None
        if perm.cid >= 0:
            self._to_hand(perm.cid)

    def leave_battlefield(self, perm: Permanent) -> None:
        """Sacrificed or out of loyalty: to the graveyard, and a creature dies."""
        self.battlefield.remove(perm)
        for p in self.battlefield:
            if p.attached_to is perm:
                p.attached_to = None
        self.to_graveyard(perm.cid)
        if self.is_creature(perm):
            self._fire("dies", subject=perm, gone=perm)
