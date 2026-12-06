"""Your graveyard (goldfish.cards.graveyard): returning cards from it,
milling yourself, what a search puts there (Entomb), casting from it
(flashback, jump-start, retrace, escape) and abilities used from it
(unearth, embalm, eternalize, encore).

A return to the battlefield takes a milestone card first, then the card
with the highest mana value; its own "when it enters" abilities trigger. A
return to your hand takes a land when the hand has none, otherwise the
spell the deck would most like to cast, as a tutor does. A spell that only
returns a card is cast only when the graveyard holds one it may return. A
search that puts a card into your graveyard takes one the deck can bring
back: a creature when something in the deck returns creatures to the
battlefield, otherwise the card with the highest mana value.

A card you may cast from the graveyard is a candidate like a card in hand,
paid with its graveyard cost; a flashback, jump-start or escape spell is
exiled as it resolves, a retrace spell goes back. Graveyard abilities use
the mana left once nothing else can be cast: unearth returns the creature
with haste and exiles it at the next end step (it is not exiled if it
leaves the battlefield another way first), embalm and eternalize make a
token copy (eternalize's is 4/4), encore one with haste for each opponent,
sacrificed at the next end step."""

from __future__ import annotations

from goldfish.cards.effect_model import Effect
from goldfish.cards.text import EM_DASH
from goldfish.engine.constants import LIFE_FLOOR
from goldfish.engine.events import Ctx
from goldfish.mana.payment import can_cast


class Graveyard:
    """Returning cards from the graveyard, milling yourself, Entomb."""

    def _card_words(self, cid: int) -> frozenset[str]:
        c = self.cards[cid]
        words = set(c.type_line.lower().replace(EM_DASH, " ").split()) | self.prep.kinds[cid]
        if c.permanent or c.is_land:
            words.add("permanent")
        return frozenset(words)

    def _grave_fits(self, cid: int, e: Effect) -> bool:
        c = self.cards[cid]
        if e.mana_value >= 0 and c.mana_value > e.mana_value:
            return False
        if e.dest == "battlefield" and not (c.permanent or c.is_land):
            return False
        if not e.types:
            return True
        words = self._card_words(cid)
        for phrase in e.types:
            ok = True
            for w in phrase.split():
                if w.startswith("non"):
                    ok = ok and w[3:].lstrip("-") not in words
                else:
                    ok = ok and w in words
            if ok:
                return True
        return False

    def _regrow_candidates(self, e: Effect, exclude: int | None = None) -> list[int]:
        return [c for c in self.graveyard if c != exclude and self._grave_fits(c, e)]

    def _regrow_pick(self, e: Effect, options: list[int]) -> int:
        named = frozenset().union(*self.prep.milestone_cids) if self.prep.milestone_cids else frozenset()
        if e.dest == "battlefield":
            return max(options, key=lambda c: (c in named, not self.cards[c].is_land, self.cards[c].mana_value, -c))
        lands = [c for c in options if self.prep.landish[c]]
        if lands and not any(self.prep.landish[c] for c in self.hand):
            return lands[0]
        spells = [c for c in options if not self.prep.landish[c]]
        if not spells:
            return options[0]
        return min(spells, key=lambda c: (c not in named, self.prep.prio[c], -self.cards[c].mana_value, c))

    def _do_regrow(self, e: Effect, ctx: Ctx | None) -> None:
        source = ctx.source if ctx is not None else None
        exclude = source.card if source is not None and e.scope == "another" else None
        if e.scope == "another" and source is None and self.resolving is not None:
            exclude = self.resolving
        options = self._regrow_candidates(e, exclude)
        if e.n < 0:
            picks = options
        else:
            picks = []
            for _ in range(e.n):
                if not options:
                    break
                pick = self._regrow_pick(e, options)
                picks.append(pick)
                options.remove(pick)
        for cid in picks:
            if cid in self.graveyard:
                self.graveyard.remove(cid)
                perm = self._deliver(cid, e.dest, tapped=e.tapped)
                if perm is None:
                    continue
                if e.scope == "attach" and source is not None and source in self.battlefield:
                    source.attached_to = perm  # Animate Dead goes on the creature it returned
                if e.haste:  # Whip of Erebos
                    perm.sick = False
                if e.until:
                    self.leave_at_end.append((perm, e.until))

    def _do_mill_self(self, e: Effect, ctx: Ctx | None) -> None:
        for _ in range(self._amount(e.n, e.count, ctx)):
            if not self.library:
                return
            self.to_graveyard(self.library.pop())

    def _graveyard_pick(self, eff: Effect) -> int | None:
        """The card a search puts into your graveyard (Entomb)."""
        def ok(cid):
            c = self.cards[cid]
            return not eff.types or bool(c.types & eff.types)

        options = [c for c in dict.fromkeys(self.library) if ok(c) and not self.prep.landish[c]]
        if not options:
            return None
        if self.prep.reanimates:
            creatures = [c for c in options if self.cards[c].creature]
            if creatures:
                return max(creatures, key=lambda c: (self.cards[c].mana_value, -c))
        return max(options, key=lambda c: (self.cards[c].mana_value, -c))

    # --- playing cards from the graveyard -----------------------------------------------

    def grave_casts(self) -> list[tuple[int, str]]:
        """(card, "graveyard") for each card you may cast from your graveyard
        now, its additional cost payable (a card or land to discard, other
        cards to exile, life above LIFE_FLOOR)."""
        out = []
        for g in dict.fromkeys(self.graveyard):
            gc = self.prep.grave_cast[g]
            if gc is None or not self.prep.castable[g]:
                continue
            if gc.discard == "card" and not self.hand:
                continue
            if gc.discard == "land" and not any(self.prep.landish[c] for c in self.hand):
                continue
            if gc.exile_others and len(self.graveyard) - 1 < gc.exile_others:
                continue
            if gc.life and self.life - gc.life < LIFE_FLOOR:
                continue
            out.append((g, "graveyard"))
        return out

    def _grave_face(self, cid: int, srcs) -> int | None:
        """0 when its graveyard cost can be paid now, else None."""
        gc = self.prep.grave_cast[cid]
        if gc.cost is None:
            return self._castable_face(cid, srcs, self.floating)
        return 0 if can_cast(gc.cost, srcs, self.floating, self.reduction(cid)) else None

    def _pay_grave_extras(self, cid: int, gc) -> None:
        """Life, the discard (jump-start: your least needed card; retrace: a
        land) and the cards escape exiles (lands, then the cheapest)."""
        self.life -= gc.life
        if gc.discard == "land":
            land = next((c for c in self.hand if self.prep.landish[c]), None)
            if land is not None:
                self.discard(land)
        elif gc.discard:
            pick = self._discard_choice()
            if pick is not None:
                self.discard(pick)
        if gc.exile_others:
            others = sorted((c for c in self.graveyard if c != cid),
                            key=lambda c: (self.prep.grave_cast[c] is not None or bool(self.prep.grave_abilities[c]),
                                           not self.prep.landish[c], self.cards[c].mana_value))
            for c in others[:gc.exile_others]:
                self.graveyard.remove(c)
                self.exile.append(c)

    def _graveyard_ability(self) -> bool:
        """Use one ability from the graveyard with the mana left, the most
        powerful creature first. Unearth and encore give haste, so they are
        used before combat only."""
        options = []
        for g in dict.fromkeys(self.graveyard):
            for a in self.prep.grave_abilities[g]:
                if a.kind in ("unearth", "encore") and self.combat_done:
                    continue
                options.append((self.base_power(g) if self.cards[g].creature else 0, -g, g, a))
        for *_, g, a in sorted(options, key=lambda o: (o[0], o[1]), reverse=True):
            if not self.pay(a.cost, keep_treasure=True):
                continue
            self.graveyard.remove(g)
            if a.kind == "unearth":
                perm = self.enter(g, haste=True)
                self._entry_effects(perm)
                self.leave_at_end.append((perm, "exile"))
                return True
            self.exile.append(g)
            alive = sum(1 for o in self.opponents if o.alive)
            for _ in range(alive if a.kind == "encore" else 1):
                perm = self.token_copy(g, haste=a.kind == "encore", until="sacrifice" if a.kind == "encore" else "")
                if perm is not None and a.kind == "eternalize":
                    perm.power = 4
            return True
        return False
