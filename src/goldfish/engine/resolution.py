"""Resolving spells and permanents entering: each effect kind has a _do_
handler taking the effect and its Ctx. The handlers for winning the game are
in kill_effects.py; these are the ones for cards, lands and mana."""

from __future__ import annotations

from goldfish.cards.model import Effect
from goldfish.config.milestones import Milestone
from goldfish.engine.events import Ctx
from goldfish.engine.permanent import Permanent


class Resolution:
    """Resolving spells and permanents entering."""

    def resolve(self, cid, copies: int = 0) -> None:
        """copies: storm copies, which resolve first and do what the spell
        does (its effects; not its ritual mana or a script)."""
        c = self.cards[cid]
        for _ in range(copies):
            for e in c.effects:
                self._apply(e, Ctx())
        perm = self.enter(cid) if c.permanent else None
        if c.ritual:
            self.floating.extend(c.ritual)
        self.resolving, self.moved_on_resolve = cid, False
        ctx = Ctx(perm)
        for e in c.effects:
            self._apply(e, ctx)
        mod = self.scripts.get(cid)
        if mod is not None and hasattr(mod, "on_resolve"):
            mod.on_resolve(self, cid)
        if not c.permanent and not self.moved_on_resolve:
            self.to_graveyard(cid)

    def enter(self, cid) -> Permanent:
        c = self.cards[cid]
        perm = Permanent(cid, tapped=c.etb_tapped, sick=c.creature and not self.has_haste(cid), mana=c.mana)
        perm.counters = self.prep.etb_counters[cid]
        perm.loyalty = self.prep.loyalty[cid]
        self.battlefield.append(perm)
        if self.prep.grants_haste[cid]:
            for p in self.battlefield:
                if self.is_creature(p):
                    p.sick = False
        if c.needs_creature:
            self.attach(perm)
        if perm.counters:
            self._fire("counters", subject=perm, amount=perm.counters, counter="+1/+1")
        self._fire("enters", subject=perm)
        return perm

    def _upkeep_scripts(self) -> None:
        """The Tier 3 scripts' on_upkeep, for each scripted permanent."""
        for perm in list(self.battlefield):
            script = self.scripts.get(perm.cid) if perm.cid >= 0 else None
            if script is not None and hasattr(script, "on_upkeep"):
                script.on_upkeep(self, perm.cid)

    def _deliver(self, cid, dest, tapped=False):
        c = self.cards[cid]
        if dest == "hand":
            self._to_hand(cid)
        elif dest == "top":
            self.library.append(cid)
        elif dest == "battlefield":
            if c.is_land:
                self.put_land(cid, 0, force_tapped=tapped)
            elif c.permanent:
                self.enter(cid)
            else:
                self._to_hand(cid)

    # --- effect handlers ----------------------------------------------------------------

    def _do_draw(self, e: Effect, ctx: Ctx | None) -> None:
        self.draw(self._amount(e.n, e.count, ctx))

    def _do_discard(self, e: Effect, ctx: Ctx | None) -> None:
        for _ in range(e.n):
            pick = self._discard_choice()
            if pick is None:
                break
            self.discard(pick)

    def _do_to_top(self, e: Effect, ctx: Ctx | None) -> None:
        for _ in range(e.n):
            pick = self._discard_choice()
            if pick is None:
                break
            self.hand.remove(pick)
            self.library.append(pick)

    def _do_land_search(self, e: Effect, ctx: Ctx | None) -> None:
        counts = self._colour_counts()
        for _ in range(e.n):
            t = self._best_land_in_library(e.land, counts)
            if t is None:
                break
            self.library.remove(t)
            self.put_land(t, 0, force_tapped=e.tapped)
            counts = self._colour_counts()
        for _ in range(e.n_hand):
            t = self._best_land_in_library(e.land, counts)
            if t is None:
                break
            self.library.remove(t)
            self._to_hand(t)
        self.shuffle_library()

    def _do_tutor(self, e: Effect, ctx: Ctx | None) -> None:
        for _ in range(e.n):
            t = self._pick_tutor_target(e)
            if t is None:
                break
            self.library.remove(t)
            self.shuffle_library()
            self._deliver(t, e.dest)

    def _do_treasure(self, e: Effect, ctx: Ctx | None) -> None:
        self.create_treasures(self._amount(e.n, e.count, ctx))

    def _do_land_from_hand(self, e: Effect, ctx: Ctx | None) -> None:
        for _ in range(e.n):
            choice = self.choose_land()
            if choice is None:
                break
            self.play_land(*choice)

    # --- choices ------------------------------------------------------------------------

    def _pick_tutor_target(self, eff: Effect):
        lib = set(self.library)

        def ok(cid):
            c = self.cards[cid]
            if not eff.types:
                return True
            return bool(c.types & eff.types) or any(t in c.type_line.lower() for t in eff.types)

        for ms, cids in zip(self.settings.milestones, self.prep.milestone_cids):
            for cid in sorted(cids):
                if cid in lib and ok(cid) and not self._milestone_done_for(ms, cid):
                    return cid
        if not any(self.prep.landish[c] for c in self.hand):
            land = next((c for c in self.library if self.prep.landish[c] and ok(c)), None)
            if land is not None:
                return land
        candidates = [c for c in lib if ok(c) and not self.prep.landish[c] and self.prep.castable[c]]
        if not candidates:
            return None
        return min(candidates, key=lambda c: (self.prep.prio[c], -self.cards[c].mana_value, c))

    def _milestone_done_for(self, ms: Milestone, cid) -> bool:
        if ms.type == "cast":
            return cid in self.cast_set
        return any(p.cid == cid for p in self.battlefield)

    def _discard_choice(self):
        lands = [c for c in self.hand if self.prep.landish[c]]
        if len(lands) > 1 or (lands and len(lands) == len(self.hand)):
            return max(lands, key=self._land_badness)
        spells = [c for c in self.hand if not self.prep.landish[c]]
        if not spells:
            return None
        return max(spells, key=lambda c: (self.cards[c].mana_value, c))
