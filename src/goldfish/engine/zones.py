"""Moving cards between zones: the graveyard, discarding, and leaving the battlefield.

Exile holds what delve and impulse draws put there (goldfish.engine.card_flow)
and what a card script adds. A commander that would go to the graveyard goes
back to the command zone."""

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
        if perm.card >= 0:
            self._to_hand(perm.card)

    def _do_self_to_top(self, e, ctx) -> None:
        """"Put cardname on top of its owner's library" (Sensei's Divining Top)."""
        perm = ctx.source if ctx is not None else None
        if perm is None or perm not in self.battlefield or perm.card < 0:
            return
        self.battlefield.remove(perm)
        for p in self.battlefield:
            if p.attached_to is perm:
                p.attached_to = None
        self.library.append(perm.card)

    def exile_permanent(self, perm: Permanent) -> None:
        """Exiled from the battlefield: it does not die."""
        self.battlefield.remove(perm)
        for p in self.battlefield:
            if p.attached_to is perm:
                p.attached_to = None
        if perm.card >= 0:
            self.exile.append(perm.card)

    def leave_battlefield(self, perm: Permanent) -> None:
        """Sacrificed, killed or out of loyalty: to the graveyard, and a
        creature dies. What was attached to it falls off once its "dies"
        triggers have been put on the queue ("whenever equipped creature dies")."""
        self.battlefield.remove(perm)
        held = [p for p in self.battlefield if p.attached_to is perm]
        self.to_graveyard(perm.card)
        if self.is_creature(perm):
            self._fire("dies", subject=perm, gone=perm)
        for p in held:
            p.attached_to = None
