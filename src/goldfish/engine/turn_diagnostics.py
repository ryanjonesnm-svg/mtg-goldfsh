"""Why a turn stalled, and colour screw."""

from __future__ import annotations

from goldfish.cards import roles
from goldfish.engine.constants import (
    SHORT_SEVERAL,
    STALL_COLOUR,
    STALL_EMPTY,
    STALL_EXPENSIVE,
    STALL_HELD,
)
from goldfish.mana.payment import can_cast, potential_mana
from goldfish.mana.sources import simple_source


class TurnDiagnostics:
    """Why a turn stalled, and colour screw."""

    @staticmethod
    def _need(cost, red) -> int:
        return max(0, cost.generic - red) + cost.x + len(cost.pips) + len(cost.twobrid)

    def _colour_screw_mask(self, srcs, total) -> tuple[int, int]:
        """Masks for (any spell held, plan spells only, that is spells the goldfish
        would cast). 0 unless we hold such a spell whose total cost is affordable but
        whose colours are not; otherwise the colours (W..G, C bits) of which one extra
        source would have unlocked it, or SHORT_SEVERAL if no single source would."""
        mask = live = 0
        for cid in dict.fromkeys(self.hand + self.command_zone):
            c = self.cards[cid]
            if not c.spells or c.role == roles.UNMATCHED:
                continue
            red = self.reduction(cid)
            for sp in c.spells:
                if sp.cost is None:
                    continue
                if self._need(sp.cost, red) <= total and not can_cast(sp.cost, srcs, self.floating, red):
                    wanted = 0
                    for pip in sp.cost.pips + sp.cost.twobrid:
                        wanted |= pip
                    fixed = 0
                    for bit in (1, 2, 4, 8, 16, 32):
                        if wanted & bit and can_cast(sp.cost, srcs + [simple_source(bit)], self.floating, red):
                            fixed |= bit
                    mask |= fixed or SHORT_SEVERAL
                    if self.prep.castable[cid]:
                        live |= fixed or SHORT_SEVERAL
        return mask, live

    def _stall_reason(self) -> int:
        """Why nothing was cast this turn (called only on such turns)."""
        spells = [c for c in dict.fromkeys(self.hand + self.command_zone) if self.cards[c].spells and not self.cards[c].is_land]
        if not spells:
            return STALL_EMPTY
        live = [c for c in spells if self.prep.castable[c]]
        if not live:
            return STALL_HELD
        srcs, _ = self.pool()
        total = potential_mana(srcs, self.floating)
        for c in live:
            red = self.reduction(c)
            if any(sp.cost is not None and self._need(sp.cost, red) <= total for sp in self.cards[c].spells):
                return STALL_COLOUR
        return STALL_EXPENSIVE
