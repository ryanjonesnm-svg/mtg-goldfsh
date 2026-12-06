"""Card flow: drawing, discarding, putting cards back, wheels (discarding or
shuffling away a hand before drawing a new one), scry and surveil, digging
for cards, and cards you may play from somewhere other than your hand.

Choices, made the way a player would in a goldfish:
- What to discard (to an effect or down to seven): a land when the hand
  holds more than one, or nothing else; otherwise the costliest spell.
- Scry and surveil keep a card on top when it is wanted soon: a land while
  your lands (on the battlefield, in hand and kept) are fewer than the
  costliest spell in hand needs (at least 4, at most 7); a spell named by a
  milestone; or a castable spell costing at most two more than your lands.
  The rest go to the bottom (scry) or the graveyard (surveil). Put back in
  any order (Ponder): the wanted ones on top; shuffled when none is.
- Digging (Impulse, Collected Company): the best of the cards that may be
  taken: a milestone card, then a land when your hand has none, then a
  castable spell (soonest castable first, then by cast priority). To the
  battlefield: the costliest first.
- Cards you may play from elsewhere: exiled by an impulse draw (until its
  window ends), the top of your library (Courser of Kruphix, Future Sight,
  Bolas's Citadel) and lands in your graveyard (Crucible of Worlds). They
  come before cards in hand of the same priority: an exiled card that is
  about to expire and the top card are cards you would not have otherwise.
  Bolas's Citadel's life payment is used while it leaves you 10 life or more."""

from __future__ import annotations

from goldfish.cards.model import Effect
from goldfish.engine.constants import LIFE_FLOOR
from goldfish.engine.events import Ctx

NEVER = 10**6  # an impulse window that does not end ("for as long as it remains exiled")
ZONE_RANK = {"exile": 0, "top": 1, "graveyard": 2, "hand": 3, "command": 3}


class CardFlow:
    """Drawing, discarding, wheels, the library's top cards, and playing cards from elsewhere."""

    # --- drawing and discarding -------------------------------------------------------------------

    def _do_draw(self, e: Effect, ctx: Ctx | None) -> None:
        n = self._amount(e.n, e.count, ctx)
        if e.that and ctx is not None and ctx.player is not None:
            self._opponent_draws(ctx.player, n)  # "that player draws" on an opponent's turn
        else:
            self.draw(n)

    def _do_discard(self, e: Effect, ctx: Ctx | None) -> None:
        for _ in range(self._amount(e.n, e.count, ctx)):
            if not self.hand:
                break
            pick = self.hand[int(self.rng.integers(len(self.hand)))] if e.scope == "random" else self._discard_choice()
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

    def _do_discard_hand(self, e: Effect, ctx: Ctx | None) -> None:
        """Discard the whole hand; ctx.amount is how many (Windfall draws that many)."""
        n = len(self.hand)
        for c in list(self.hand):
            self.discard(c)
        if ctx is not None:
            ctx.amount = n

    def _do_shuffle_in(self, e: Effect, ctx: Ctx | None) -> None:
        """Shuffle the hand (and the graveyard: Timetwister) into the library;
        ctx.amount is how many cards the hand held (Winds of Change draws that many).
        Scope "bottom": the hand goes on the bottom, unshuffled (Teferi's Puzzle Box)."""
        if e.that and ctx is not None and ctx.player is not None:
            ctx.amount = 0  # an opponent's hand is not modelled
            return
        n = len(self.hand)
        if e.scope == "bottom":
            self.library[:0] = self.hand
            self.hand = []
            if ctx is not None:
                ctx.amount = n
            return
        self.library.extend(self.hand)
        self.hand = []
        if e.scope == "hand_graveyard":
            self.library.extend(self.graveyard)
            self.graveyard = []
        self.shuffle_library()
        if ctx is not None:
            ctx.amount = n

    def _discard_choice(self, keep=None):
        """The card to discard; keep: a card that may not be (the spell being cast)."""
        hand = [c for c in self.hand if c != keep] if keep is not None else self.hand
        lands = [c for c in hand if self.prep.landish[c]]
        if len(lands) > 1 or (lands and len(lands) == len(hand)):
            return max(lands, key=self._land_badness)
        spells = [c for c in hand if not self.prep.landish[c]]
        if not spells:
            return None
        return max(spells, key=lambda c: (self.cards[c].mana_value, c))

    # --- the top of the library -------------------------------------------------------------------

    def _top(self, n: int) -> list[int]:
        """Take the top n cards off the library, the top one first."""
        n = min(n, len(self.library))
        out = [self.library.pop() for _ in range(n)]
        for c in out:
            self.first_seen.setdefault(c, max(self.turn, 1))
        return out

    def _wanted_on_top(self, cid: int, kept_lands: int) -> bool:
        """Whether scry keeps this card on top (see the module docstring)."""
        if self.prep.landish[cid]:
            hand_lands = sum(1 for c in self.hand if self.prep.landish[c])
            need = max([4] + [self.cards[c].mana_value for c in self.hand if not self.prep.landish[c] and self.prep.castable[c]])
            return self.lands_on_battlefield() + hand_lands + kept_lands < min(need, 7)
        if any(cid in cids for cids in self.prep.milestone_cids):
            return True
        return self.prep.castable[cid] and self.cards[cid].mana_value <= self.lands_on_battlefield() + 2

    def _do_scry(self, e: Effect, ctx: Ctx | None) -> None:
        self._look_and_sort(self._amount(e.n, e.count, ctx), e.scope)

    def _do_surveil(self, e: Effect, ctx: Ctx | None) -> None:
        self._look_and_sort(self._amount(e.n, e.count, ctx), "surveil")

    def _look_and_sort(self, n: int, how: str) -> None:
        """Scry (how ""), surveil, or put back in any order (how "reorder",
        "reorder_shuffle"): the wanted cards stay on top, in the order seen."""
        top = self._top(n)
        keep, rest, kept_lands = [], [], 0
        for c in top:
            if self._wanted_on_top(c, kept_lands):
                keep.append(c)
                kept_lands += self.prep.landish[c]
            else:
                rest.append(c)
        if how.startswith("reorder"):
            if not keep and how == "reorder_shuffle":
                self.library.extend(rest)
                self.shuffle_library()
                return
            self.library.extend(reversed(rest))  # under the wanted ones
        elif how == "surveil":
            self.graveyard.extend(rest)
        else:
            self.library[:0] = rest
        self.library.extend(reversed(keep))

    def _do_dig(self, e: Effect, ctx: Ctx | None) -> None:
        """Look at the top n, take up to n_hand that fit (all of them when
        n_hand is -1), and put the rest on the bottom or into the graveyard."""
        seen = self._top(self._amount(e.n, e.count, ctx))
        fits = [c for c in seen if self._fits(c, e.types, e.mana_value)]
        k = len(fits) if e.n_hand < 0 else e.n_hand
        if e.dest == "battlefield":
            picks = sorted(fits, key=lambda c: (-self.cards[c].mana_value, c))[:k]
        else:
            picks = sorted(fits, key=self._take_rank)[:k]
        for c in picks:
            seen.remove(c)
            if e.dest == "battlefield":
                self._deliver(c, "battlefield", e.tapped)
            else:
                self._to_hand(c)
        if e.scope == "graveyard":
            self.graveyard.extend(seen)
        else:
            self.library[:0] = seen

    def _fits(self, cid: int, types: frozenset[str], mana_value: int) -> bool:
        """Of `types` and mana value `mana_value` or less (-1: any): every
        "non" type must hold ("a noncreature, nonland card"), then any of
        the others ("a creature or land card")."""
        c = self.cards[cid]
        if mana_value >= 0 and (c.is_land or c.mana_value > mana_value):
            return False
        if "nonland" in types and c.is_land:
            return False
        if "noncreature" in types and c.creature:
            return False
        others = [t for t in types if t not in ("nonland", "noncreature")]
        for t in others:
            if t == "permanent" and (c.permanent or c.is_land):
                return True
            if t in ("land", "basic") and c.is_land and (t == "land" or "basic" in c.types):
                return True
            if t in c.types or (t == "legendary" and c.legendary):
                return True
        return not others

    def _take_rank(self, cid: int) -> tuple:
        """Best card to take first (see the module docstring)."""
        if any(cid in cids for cids in self.prep.milestone_cids):
            return (0, 0, 0, cid)
        if self.prep.landish[cid]:
            return (1 if not any(self.prep.landish[c] for c in self.hand) else 4, 0, 0, cid)
        if not self.prep.castable[cid]:
            return (5, 0, 0, cid)
        soon = self.cards[cid].mana_value <= self.lands_on_battlefield() + 2
        return (2 if soon else 3, self.prep.prio[cid], -self.cards[cid].mana_value, cid)

    # --- playing cards from elsewhere -------------------------------------------------------------

    def _do_impulse(self, e: Effect, ctx: Ctx | None) -> None:
        """Exile the top n; they may be played until the window ends."""
        last = {"turn": self.turn, "next_turn": self.turn + 1}.get(e.dest, NEVER)
        for c in self._top(self._amount(e.n, e.count, ctx)):
            self.exile.append(c)
            self.playable[c] = (last, "spell" in e.types)

    def _expire_playable(self) -> None:
        """At cleanup: exiled cards whose window ended stay in exile."""
        if self.playable:
            self.playable = {c: v for c, v in self.playable.items() if v[0] > self.turn}

    def _play_rules(self) -> frozenset[str]:
        """Permissions to play from the top of the library or the graveyard
        (goldfish.cards.play_from) of the permanents on the battlefield."""
        rules: set[str] = set()
        for p in self.battlefield:
            if p.cid >= 0 and self.prep.play_from[p.cid]:
                rules |= self.prep.play_from[p.cid]
        return frozenset(rules)

    def elsewhere(self, lands: bool) -> list[tuple[int, str]]:
        """(card, zone) for the lands (lands True) or spells you may play now
        from outside your hand: "exile", "top" or "graveyard"."""
        out = [(c, "exile") for c, (_last, spells_only) in self.playable.items()
               if self.cards[c].is_land == lands and not (lands and spells_only)]
        if not self.prep.any_play_from:
            return out
        rules = self._play_rules()
        if not rules:
            return out
        if self.library:
            top = self.library[-1]
            c = self.cards[top]
            if lands and c.is_land and "top:land" in rules:
                out.append((top, "top"))
            elif not lands and not c.is_land and self._top_spell_ok(c, rules):
                out.append((top, "top"))
        if lands and "graveyard:land" in rules:
            out.extend((g, "graveyard") for g in dict.fromkeys(self.graveyard) if self.cards[g].is_land)
        return out

    @staticmethod
    def _top_spell_ok(c, rules: frozenset[str]) -> bool:
        if "top:spell" in rules:
            return True
        if "top:colorless" in rules and not c.colours:
            return True
        return any(f"top:{t}" in rules for t in c.types)

    def _life_pays(self, cid: int, zone: str) -> bool:
        """Whether this spell from the top of the library is paid with life
        (Bolas's Citadel): only while that leaves LIFE_FLOOR life or more."""
        if zone != "top" or not self.prep.any_play_from or "top:life" not in self._play_rules():
            return False
        return self.life - int(self.cards[cid].mana_value) >= LIFE_FLOOR

    def take_from(self, cid: int, zone: str) -> None:
        """Take a card you are playing out of its zone."""
        if zone == "hand":
            self.hand.remove(cid)
        elif zone == "command":
            self.command_zone.remove(cid)
        elif zone == "exile":
            self.exile.remove(cid)
            del self.playable[cid]
        elif zone == "top":
            self.library.pop()
        elif zone == "graveyard":
            self.graveyard.remove(cid)
        if zone != "command":
            self.first_seen.setdefault(cid, max(self.turn, 1))
