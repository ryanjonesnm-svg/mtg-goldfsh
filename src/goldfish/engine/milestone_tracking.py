"""Recording the turn each milestone is first reached."""

from __future__ import annotations


class MilestoneTracking:
    """Recording the turn each milestone is first reached. Combo milestones
    are checked by ComboReadiness (goldfish.engine.combo_ready)."""

    def check_milestones(self, mana_now, srcs=None) -> None:
        bf_cids = None
        for k, ms in enumerate(self.settings.milestones):
            if self.ms_turn[k]:
                continue
            t = ms.type
            hit = False
            if t == "cast":
                hit = bool(self.cast_set & self.prep.milestone_cids[k])
            elif t == "mana_available":
                hit = mana_now is not None and mana_now >= ms.amount
            elif t == "combo":
                if srcs is None:
                    srcs, _ = self.pool()
                hit = self._combo_ready(k, srcs)
            else:
                if bf_cids is None:
                    bf_cids = {p.cid for p in self.battlefield}
                cids = self.prep.milestone_cids[k]
                if t == "all_on_battlefield":
                    hit = cids <= bf_cids
                elif t == "any_on_battlefield":
                    hit = bool(cids & bf_cids)
                elif t == "some_on_battlefield":
                    hit = len(cids & bf_cids) >= ms.count
                elif t == "count_type":
                    hit = self._count_type(ms.card_type) >= ms.count
            if hit:
                self.ms_turn[k] = self.turn

    def _count_type(self, want: str) -> int:
        n = 0
        for p in self.battlefield:
            if p.treasure:
                n += want in ("artifact", "token", "treasure")
            elif p.cid < 0:
                n += want in p.kinds
            elif want in self.cards[p.cid].types or (want == "land" and p.is_land) or (want == "token" and p.token):
                n += 1
        return n
