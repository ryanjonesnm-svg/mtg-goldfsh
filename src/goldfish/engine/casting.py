"""Paying for and casting spells in the main phase. A finisher (a pump, or
an X spell that kills) waits until it wins something (finishers.py)."""

from __future__ import annotations

from goldfish.cards import roles
from goldfish.engine.constants import PRIO_FREE_RAMP, PRIO_PLAN, PRIO_RAMP
from goldfish.engine.finishers import with_x
from goldfish.engine.mana_pool import HandCard
from goldfish.engine.permanent import Permanent
from goldfish.mana.cost import Cost
from goldfish.mana.payment import apply_plan, can_cast, plan_payment


class Casting:
    """Paying for and casting spells in the main phase. A finisher (a pump, or
an X spell that kills) waits until it wins something (finishers.py)."""

    def reduction(self, cid) -> int:
        """Generic mana a spell costs less: card scripts' reductions, and
        reducers on the battlefield (Medallions, Herald's Horn)."""
        card = self.cards[cid]
        n = sum(int(fn(card)) for fn in self.reductions) if self.reductions else 0
        if self.prep.affinity[cid]:
            n += self.affinity(cid)
        if (sr := self.prep.self_reduction[cid]) is not None:  # The Great Henge, Ghalta
            if sr.condition is not None:
                n += sr.per if self._condition_met(sr.condition, None) else 0
            else:
                n += sr.per * self._amount(0, sr.count, None)
        if self.prep.any_reducer:
            chosen = self.prep.chosen_type
            for p in self.battlefield:
                if p.cid >= 0:
                    for r in self.prep.reducers[p.cid]:
                        if r.first and self._cast_one_like(r):
                            continue  # "the first creature spell you cast each turn"
                        if r.applies(card.types, card.subtypes, card.colours, chosen, card.mana_value):
                            n += r.amount
        return n

    def _cast_one_like(self, r) -> bool:
        """Whether a spell a first-each-turn reducer counts was cast this turn."""
        return bool(r.types & self.cast_types_this_turn) if r.types else self.casts_this_turn > 0

    def _castable_face(self, cid, srcs, floating):
        red = self.reduction(cid) + (len(self.alt_helpers(cid)) if self.prep.alt_pay[cid] else 0)
        x_sink = self.prep.x_sink[cid]
        for i, sp in enumerate(self.cards[cid].spells):
            if can_cast(with_x(sp.cost, 1) if x_sink else sp.cost, srcs, floating, red):  # an X sink wants X of 1 or more
                return i
        return None

    def pay(self, cost: Cost | None, reduction: int = 0, keep_treasure: bool = False, for_cid: int | None = None) -> bool:
        """Pay a cost from this turn's mana, tapping and sacrificing sources.
        for_cid: the spell it pays for, which may use mana spent only on such
        spells. False, with nothing changed, when it cannot be paid."""
        srcs, refs = self.pool(keep_treasure, for_cid)
        plan = plan_payment(cost, srcs, self.floating, reduction)
        if plan is None:
            return False
        tapped, sacrificed, self.floating = apply_plan(plan, srcs, self.floating)
        for i in tapped:
            refs[i].tapped = True
        for i in sacrificed:
            if isinstance(refs[i], HandCard):  # Simian Spirit Guide: exiled from the hand
                self.hand.remove(refs[i].cid)
                self.exile.append(refs[i].cid)
            else:
                self.leave_battlefield(refs[i])
        if cost is not None:
            self.spent_this_turn += cost.min_total - min(reduction, cost.generic)
        return True

    def cast(self, cid, face, zone: str = "hand") -> bool:
        """Cast a card from a zone: hand, command, exile, top (of the library) or graveyard."""
        x = 0
        grave = self.prep.grave_cast[cid] if zone == "graveyard" else None
        if self._life_pays(cid, zone):
            self.life -= int(self.cards[cid].mana_value)  # Bolas's Citadel: life instead of mana
        else:
            cost = grave.cost if grave is not None and grave.cost is not None else self.cards[cid].spells[face].cost
            x = self._max_x(cost, self.reduction(cid)) if self.prep.x_finisher[cid] or self.prep.x_sink[cid] else 0
            if x > 1:
                cost = with_x(cost, x)
            red = self.reduction(cid)
            k = self._alt_count(cid, cost, red) if self.prep.alt_pay[cid] else 0
            if not self.pay(cost, red + k, for_cid=cid):
                return False
            if k:
                self.use_alt_helpers(cid, k)
        if self.cards[cid].sac_cost:
            fodder = self._fodder(cid)
            if fodder is not None:
                self.leave_battlefield(fodder)
        self.take_from(cid, zone)
        if self.prep.discard_land[cid]:  # Mox Diamond: discard a land as it would enter
            lands = [c for c in self.hand if self.prep.landish[c] and not self.cards[c].is_mdfc_land]
            if lands:
                self.discard(max(lands, key=self._land_badness))
        if grave is not None:
            self._pay_grave_extras(cid, grave)
        for _ in range(self.cards[cid].discard_cost):  # "as an additional cost, discard a card"
            pick = self._discard_choice()
            if pick is not None:
                self.discard(pick)
        self.cast_set.add(cid)
        self.first_cast.setdefault(cid, self.turn)
        self.casts_this_turn += 1
        self.cast_types_this_turn |= self.cards[cid].types
        self.cast_count[cid] = self.cast_count.get(cid, 0) + 1
        self.cast_from_hand = zone == "hand"
        self.casting, self.stack_copies, self.ability_copies = cid, 0, 0
        self._cast_triggers(cid)
        copies = self.stack_copies + (self.casts_this_turn - 1 if self.prep.storm[cid] else 0)
        self.casting = None
        self.x_paid = max(1, x)
        self.exile_after = cid if grave is not None and grave.kind != "retrace" else None
        self.resolve(cid, copies=copies)
        self.exile_after = None
        self.x_paid = 1
        if grave is not None and grave.counters:  # "it escapes with two +1/+1 counters on it"
            perm = next((p for p in reversed(self.battlefield) if p.card == cid), None)
            if perm is not None:
                self._put_counters(perm, "+1/+1", grave.counters)
        sac = self.prep.grave_cast[cid]
        if sac is not None and sac.sac_unless_escaped and not (grave is not None and grave.kind == "escape"):
            perm = next((p for p in reversed(self.battlefield) if p.card == cid), None)
            if perm is not None:
                self.leave_battlefield(perm)  # Uro cast from the hand: its entering happens, then it goes
        return True

    def _cast_triggers(self, cid: int) -> None:
        """The abilities casting it triggers wait together, in the order
        goldfish.engine.copies gives, then resolve before it."""
        was = self.draining
        self.draining = True
        try:
            if self.prep.cast_self[cid]:
                self._fire_cast_self(cid)
            self._fire("cast", subject=cid)
        finally:
            self.draining = was
        self._order_cast_triggers()
        if not self.draining:
            self._drain()

    def _alt_count(self, cid, cost: Cost, red: int) -> int:
        """How many delve cards or convoke and improvise permanents pay part
        of the generic cost: delve as many as it can, the others as few as
        the payment needs."""
        have = len(self.alt_helpers(cid))
        room = max(0, cost.generic - red)
        if self.prep.alt_pay[cid] == "delve":
            return min(have, room)
        srcs = self.pool(for_cid=cid)[0]
        for k in range(min(have, room) + 1):
            if can_cast(cost, srcs, self.floating, red + k):
                return k
        return min(have, room)

    def _fodder(self, cid) -> Permanent | None:
        """What to sacrifice for a spell's additional cost ("sacrifice a
        creature"): a token first, then a tapped land, then the cheapest
        permanent that is neither a commander nor named by a milestone."""
        need = self.cards[cid].sac_cost
        named = frozenset().union(*self.prep.milestone_cids) if self.prep.milestone_cids else frozenset()

        def fits(p: Permanent) -> bool:
            if p.card in self.prep.commanders or (p.cid >= 0 and p.cid in named):
                return False
            if "permanent" in need:
                return True
            kinds = p.kinds if p.cid < 0 else self.prep.kinds[p.cid]
            return bool((kinds | ({"land"} if p.is_land else set())) & need)

        options = [p for p in self.battlefield if fits(p)]
        if not options:
            return None
        return min(options, key=lambda p: (not p.token, not (p.is_land and p.tapped),
                                           self.cards[p.cid].mana_value if p.cid >= 0 else 0))

    def _candidates(self, srcs):
        """(key, card, face, zone) for each spell castable now, best first."""
        out = []
        in_hand = set(self.hand)
        sources = [(c, "hand" if c in in_hand else "command") for c in dict.fromkeys(self.hand + self.command_zone)]
        sources += self.elsewhere(lands=False)
        if self.prep.any_grave_cast:
            sources += self.grave_casts()
        has_creature = None
        for cid, zone in sources:
            if not self.prep.castable[cid]:
                continue
            if self.cards[cid].sac_cost and self._fodder(cid) is None:
                continue  # nothing to sacrifice for its additional cost
            if self.cards[cid].discard_cost and sum(1 for c in self.hand if c != cid) < self.cards[cid].discard_cost:
                continue  # nothing to discard for its additional cost
            if self.prep.discard_land[cid] and not any(self.prep.landish[c] and not self.cards[c].is_mdfc_land for c in self.hand):
                continue  # Mox Diamond needs a land card to discard
            if self.prep.imprint_mana[cid] and not [c for c in self._imprint_options() if c != cid]:
                continue  # Chrome Mox needs a card to exile
            if self.cards[cid].needs_creature:
                if has_creature is None:
                    has_creature = any(self.is_creature(p) for p in self.battlefield)
                if not has_creature:
                    continue  # an Aura needs a creature to go on
            if self.prep.enchant_land[cid] is not None and self.land_for_aura(cid) is None:
                continue  # an Aura that needs a land (a Forest) to go on
            if (cl := self.prep.clone[cid]) is not None and self.copy_target(cl.types, legendary_ok=cl.nonlegendary) is None:
                continue  # a clone needs something to copy
            if (rg := self.prep.grave_target[cid]) is not None and not self._regrow_candidates(rg, cid):
                continue  # Reanimate needs a card in the graveyard
            if zone == "graveyard" and self.prep.grave_cast[cid] is not None:
                face = self._grave_face(cid, self.pool(for_cid=cid)[0] if self.prep.spend_limited else srcs)
            else:
                face = 0 if self._life_pays(cid, zone) else self._castable_face(
                    cid, self.pool(for_cid=cid)[0] if self.prep.spend_limited else srcs, self.floating)
            if face is None:
                continue
            if self.prep.finisher[cid] and not self._finisher_ready(cid, face):
                continue  # held for the turn it wins
            c = self.cards[cid]
            pr = self.prep.prio[cid]
            mv = c.mana_value
            # The top card and an exiled card about to expire before the rest
            # of the same priority; then ramp cheapest first, the rest biggest first.
            soon = 0 if zone == "top" or (zone == "exile" and self.playable[cid][0] <= self.turn) else 1
            key = (pr, soon, mv if pr in (PRIO_FREE_RAMP, PRIO_RAMP) else -mv, cid)
            out.append((key, cid, face, zone))
        # A storm spell goes after everything else, for the most copies, and
        # an X sink after the rest, for the most X.
        out.sort(key=lambda o: (self.prep.storm[o[1]] or self.prep.x_sink[o[1]], o[0]))
        return out

    def _ramp_first(self, top, cands, srcs):
        """Before casting a plan card, cast a rock if the plan card stays castable after."""
        _, pcid, pface, _ = top
        for key, cid, face, zone in cands:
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
                return (key, cid, face, zone)
        return None

    def _try_ritual(self, srcs) -> bool:
        rituals = [c for c in dict.fromkeys(self.hand) if self.cards[c].role == roles.RITUAL and self.cards[c].ritual]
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
                    return self.cast(rid, face)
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
                if self.prep.any_grave_abilities and self._graveyard_ability():
                    continue
                if self.prep.any_clamp and self._clamp():
                    continue
                break
            top = cands[0]
            if top[0][0] == PRIO_PLAN:
                first = self._ramp_first(top, cands, srcs)
                if first is not None:
                    top = first
            _, cid, face, zone = top
            if not self.cast(cid, face, zone):
                break
            self.check_milestones(None)
