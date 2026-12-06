"""Paying for and casting spells in the main phase. A finisher (a pump, or
an X spell that kills) waits until it wins something (finishers.py)."""

from __future__ import annotations

from goldfish.cards import roles
from goldfish.engine.constants import PRIO_FREE_RAMP, PRIO_PLAN, PRIO_RAMP
from goldfish.engine.finishers import with_x
from goldfish.engine.permanent import Permanent
from goldfish.mana.cost import Cost
from goldfish.mana.payment import apply_plan, can_cast, plan_payment
from goldfish.mana.sources import ManaProfile


class Casting:
    """Paying for and casting spells in the main phase. A finisher (a pump, or
an X spell that kills) waits until it wins something (finishers.py)."""

    def pool(self, keep_treasure: bool = False):
        """Untapped mana sources. keep_treasure leaves out sources that are
        sacrificed for mana (Treasure)."""
        srcs: list[ManaProfile] = []
        refs: list[Permanent] = []
        for p in self.battlefield:
            if p.mana is not None and not p.tapped and not p.sick and not (keep_treasure and p.mana.sacrifice):
                srcs.append(p.mana)
                refs.append(p)
        return srcs, refs

    def reduction(self, cid) -> int:
        """Generic mana a spell costs less: card scripts' reductions, and
        reducers on the battlefield (Medallions, Herald's Horn)."""
        card = self.cards[cid]
        n = sum(int(fn(card)) for fn in self.reductions) if self.reductions else 0
        if self.prep.any_reducer:
            chosen = self.prep.chosen_type
            for p in self.battlefield:
                if p.cid >= 0:
                    for r in self.prep.reducers[p.cid]:
                        if r.applies(card.types, card.subtypes, card.colours, chosen):
                            n += r.amount
        return n

    def _castable_face(self, cid, srcs, floating):
        red = self.reduction(cid)
        for i, sp in enumerate(self.cards[cid].spells):
            if can_cast(sp.cost, srcs, floating, red):
                return i
        return None

    def pay(self, cost: Cost | None, reduction: int = 0, keep_treasure: bool = False) -> bool:
        """Pay a cost from this turn's mana, tapping and sacrificing sources.
        False, with nothing changed, when it cannot be paid."""
        srcs, refs = self.pool(keep_treasure)
        plan = plan_payment(cost, srcs, self.floating, reduction)
        if plan is None:
            return False
        tapped, sacrificed, self.floating = apply_plan(plan, srcs, self.floating)
        for i in tapped:
            refs[i].tapped = True
        for i in sacrificed:
            self.leave_battlefield(refs[i])
        if cost is not None:
            self.spent_this_turn += cost.min_total - min(reduction, cost.generic)
        return True

    def cast(self, cid, face, from_cz) -> bool:
        cost = self.cards[cid].spells[face].cost
        x = self._max_x(cost, self.reduction(cid)) if self.prep.x_finisher[cid] else 0
        if x > 1:
            cost = with_x(cost, x)
        if not self.pay(cost, self.reduction(cid)):
            return False
        if from_cz:
            self.command_zone.remove(cid)
        else:
            self.hand.remove(cid)
        self.cast_set.add(cid)
        self.first_cast.setdefault(cid, self.turn)
        self.casts_this_turn += 1
        self.cast_count[cid] = self.cast_count.get(cid, 0) + 1
        self.cast_from_hand = not from_cz
        if self.prep.cast_self[cid]:
            self._fire_cast_self(cid)
        self._fire("cast", subject=cid)
        self.x_paid = max(1, x)
        self.resolve(cid, copies=self.casts_this_turn - 1 if self.prep.storm[cid] else 0)
        self.x_paid = 1
        return True

    def _candidates(self, srcs):
        out = []
        cz = set(self.command_zone)
        has_creature = None
        for cid in dict.fromkeys(self.hand + self.command_zone):
            if not self.prep.castable[cid]:
                continue
            if self.cards[cid].needs_creature:
                if has_creature is None:
                    has_creature = any(self.is_creature(p) for p in self.battlefield)
                if not has_creature:
                    continue  # an Aura needs a creature to go on
            face = self._castable_face(cid, srcs, self.floating)
            if face is None:
                continue
            if self.prep.finisher[cid] and not self._finisher_ready(cid, face):
                continue  # held for the turn it wins
            c = self.cards[cid]
            pr = self.prep.prio[cid]
            mv = c.mana_value
            # Ramp: cheapest first. Everything else: biggest first.
            key = (pr, mv if pr in (PRIO_FREE_RAMP, PRIO_RAMP) else -mv, cid)
            out.append((key, cid, face, cid in cz and cid not in self.hand))
        # A storm spell goes after everything else, for the most copies.
        out.sort(key=lambda o: (self.prep.storm[o[1]], o[0]))
        return out

    def _ramp_first(self, top, cands, srcs):
        """Before casting a plan card, cast a rock if the plan card stays castable after."""
        _, pcid, pface, _ = top
        for key, cid, face, from_cz in cands:
            c = self.cards[cid]
            if key[0] != PRIO_RAMP or c.role != roles.MANA_ROCK or c.etb_tapped or c.mana is None:
                continue
            plan = plan_payment(c.spells[face].cost, srcs, self.floating, self.reduction(cid))
            if plan is None:
                continue
            tapped, _sac, floating = apply_plan(plan, srcs, self.floating)
            after = [s for i, s in enumerate(srcs) if i not in set(tapped)] + [c.mana]
            pcost = self.cards[pcid].spells[pface].cost
            if can_cast(pcost, after, floating, self.reduction(pcid)):
                return (key, cid, face, from_cz)
        return None

    def _try_ritual(self, srcs) -> bool:
        rituals = [c for c in dict.fromkeys(self.hand) if self.cards[c].role == roles.RITUAL]
        for rid in rituals:
            face = self._castable_face(rid, srcs, self.floating)
            if face is None:
                continue
            plan = plan_payment(self.cards[rid].spells[face].cost, srcs, self.floating, self.reduction(rid))
            tapped, _sac, floating = apply_plan(plan, srcs, self.floating)
            after = [s for i, s in enumerate(srcs) if i not in set(tapped)]
            floating = floating + list(self.cards[rid].ritual)
            for cid in dict.fromkeys(self.hand + self.command_zone):
                if cid == rid or not self.prep.castable[cid]:
                    continue
                if self._castable_face(cid, srcs, self.floating) is None and self._castable_face(cid, after, floating) is not None:
                    return self.cast(rid, face, False)
        return False

    def main_phase(self) -> None:
        guard = 0
        while guard < 200:
            guard += 1
            if self.land_drops_left > 0:
                choice = self.choose_land()
                if choice is not None:
                    self.play_land(*choice)
                    self.land_drops_left -= 1
                    self.land_played = True
                    continue
            srcs, _ = self.pool()
            cands = self._candidates(srcs)
            if not cands:
                if self._try_ritual(srcs):
                    continue
                break
            top = cands[0]
            if top[0][0] == PRIO_PLAN:
                first = self._ramp_first(top, cands, srcs)
                if first is not None:
                    top = first
            _, cid, face, from_cz = top
            if not self.cast(cid, face, from_cz):
                break
            self.check_milestones(None)
