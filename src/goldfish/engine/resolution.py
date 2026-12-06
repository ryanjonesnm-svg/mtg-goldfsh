"""Resolving spells and permanents entering: each effect kind has a _do_
handler taking the effect and its Ctx. The handlers for winning the game are
in kill_effects.py, for card flow (draws, discards, wheels) in card_flow.py;
these are the ones for searches, lands, mana and optional costs.

Optional costs ("you may pay {1}. if you do, draw a card"): mana is paid
when it is there (Treasures are kept), a discard is made when the hand holds
enough cards (your least needed), and a sacrifice uses a token of the type
(never a Treasure or a card) or, for a land, a tapped land first. The
effects after it happen only when it was paid."""

from __future__ import annotations

from goldfish.cards.model import Effect
from goldfish.config.milestones import Milestone
from goldfish.engine.events import Ctx
from goldfish.engine.permanent import Permanent


class Resolution:
    """Resolving spells and permanents entering."""

    def resolve(self, cid, copies: int = 0) -> None:
        """copies: storm copies and copies made as it was cast, which resolve
        first: a copy of an instant or sorcery does what the spell does (its
        effects; not its ritual mana or a script), a copy of a permanent spell
        enters as a token (goldfish.engine.copies)."""
        c = self.cards[cid]
        for _ in range(copies):
            if c.permanent:
                self.token_copy(cid)
            else:
                for e in c.effects:
                    self._apply(e, Ctx())
        perm = None
        if c.permanent:
            perm = self._enter_clone(cid) if self.prep.clone[cid] is not None else self.enter(cid)
        if c.ritual:
            self.floating.extend(c.ritual)
        self.resolving, self.moved_on_resolve = cid, False
        if perm is not None:
            self._entry_effects(perm)
        elif not c.permanent:
            ctx = Ctx(None)
            for e in c.effects:
                self._apply(e, ctx)
        mod = self.scripts.get(cid)
        if mod is not None and hasattr(mod, "on_resolve"):
            mod.on_resolve(self, cid)
        if not c.permanent and not self.moved_on_resolve:
            if self.exile_after == cid:  # flashback, jump-start, escape
                self.exile.append(cid)
            else:
                self.to_graveyard(cid)

    def _entry_effects(self, perm: Permanent) -> None:
        """A permanent's own "when it enters" effects, once for each time
        they trigger (goldfish.engine.doubling)."""
        effects = self.cards[perm.cid].effects
        if not effects:
            return
        for _ in range(self._trigger_times(perm, "enters", perm)):
            ctx = Ctx(perm)
            for e in effects:
                self._apply(e, ctx)

    def enter(self, cid, card: int | None = None, haste: bool = False, nonlegendary: bool = False) -> Permanent:
        """cid enters the battlefield. card: the card it physically is, when
        it is a copy (a token copy, or a clone); haste: a copy given haste."""
        c = self.cards[cid]
        perm = Permanent(cid, tapped=c.etb_tapped, sick=c.creature and not (haste or self.has_haste(cid)), mana=c.mana, card=card)
        perm.nonlegendary = nonlegendary
        perm.counters = self.prep.etb_counters[cid]
        if self.prep.etb_counters_rule[cid]:  # "enters with X +1/+1 counters"
            perm.counters += self._amount(0, self.prep.etb_counters_rule[cid], Ctx(perm))
        perm.loyalty = self.prep.loyalty[cid]
        if self.prep.imprint_mana[cid]:  # Chrome Mox
            self._imprint(perm)
        self._entering_counters(perm)
        self.battlefield.append(perm)
        if self.prep.grants_haste[cid]:
            for p in self.battlefield:
                if self.is_creature(p):
                    p.sick = False
        if c.needs_creature:
            self.attach(perm)
        elif self.prep.enchant_land[cid] is not None:
            perm.attached_to = self.land_for_aura(cid)  # Wild Growth
        if c.legendary:
            self._legend_rule(perm)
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

    def _deliver(self, cid, dest, tapped=False) -> Permanent | None:
        """Put cid in dest; the permanent, when it enters."""
        c = self.cards[cid]
        if dest == "hand":
            self._to_hand(cid)
        elif dest == "top":
            self.library.append(cid)
        elif dest == "graveyard":
            self.to_graveyard(cid)
        elif dest == "battlefield":
            if c.is_land:
                self.put_land(cid, 0, force_tapped=tapped)
            elif c.permanent:
                perm = self.enter(cid)
                if tapped:
                    perm.tapped = True
                self._entry_effects(perm)  # its own "when it enters" abilities
                return perm
            else:
                self._to_hand(cid)
        return None

    # --- effect handlers ----------------------------------------------------------------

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

    def _do_add_mana(self, e: Effect, ctx: Ctx | None) -> None:
        """Mana a trigger adds (Lotus Cobra): it stays in the pool for the rest of the turn."""
        self.floating = list(self.floating) + [e.mana] * self._amount(e.n, e.count, ctx)

    def _do_treasure(self, e: Effect, ctx: Ctx | None) -> None:
        self.create_treasures(self._amount(e.n, e.count, ctx))

    def _do_extra_land_now(self, e: Effect, ctx: Ctx | None) -> None:
        """Explore: another land drop this turn."""
        self.land_drops_left += e.n

    def _do_untap_lands(self, e: Effect, ctx: Ctx | None) -> None:
        """Frantic Search, Peregrine Drake: untap your tapped lands (of the
        types named), the ones that make the most mana first."""
        tapped = [p for p in self.battlefield if p.is_land and p.tapped and p.mana is not None
                  and (not e.types or (p.face is not None and p.face.subtypes & e.types))]
        tapped.sort(key=lambda p: -max(len(o.units) for o in p.mana.options))
        for p in tapped if e.n < 0 else tapped[:e.n]:
            p.tapped = False

    def _do_land_from_hand(self, e: Effect, ctx: Ctx | None) -> None:
        for _ in range(e.n):
            choice = self.choose_land(hand_only=True)
            if choice is None:
                break
            self.play_land(*choice)

    def _do_optional_cost(self, e: Effect, ctx: Ctx | None) -> None:
        self.optional_paid = self._pay_optional(e)

    def _pay_optional(self, e: Effect) -> bool:
        if e.scope == "mana":
            return self.pay(e.cost, keep_treasure=True)
        if e.scope == "discard":
            if len(self.hand) < e.n:
                return False
            for _ in range(e.n):
                self.discard(self._discard_choice())
            return True
        fodder = self._optional_fodder(e.types)
        if fodder is None:
            return False
        self.leave_battlefield(fodder)
        return True

    def _optional_fodder(self, types: frozenset[str]) -> Permanent | None:
        """A token of one of the types (not a Treasure), or for "land" your
        worst land, tapped ones first; never a commander or another card."""
        tokens = [p for p in self.battlefield if p.token and not p.treasure and p.kinds & types]
        if tokens:
            return tokens[0]
        if "land" in types:
            lands = [p for p in self.battlefield if p.is_land and p.cid >= 0]
            if lands:
                return max(lands, key=lambda p: (p.tapped, self._land_badness(p.cid)))
        return None

    # --- choices ------------------------------------------------------------------------

    def _pick_tutor_target(self, eff: Effect):
        if eff.dest == "graveyard":
            return self._graveyard_pick(eff)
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

