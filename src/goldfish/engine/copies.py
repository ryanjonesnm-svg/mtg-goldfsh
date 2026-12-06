"""Copies: of the spell being cast, of triggered abilities, token copies of
permanents, clones, and the legend rule.

The stack is modelled for one spell at a time: the abilities its casting
triggers (its own "when you cast it" and the "whenever you cast" ones on the
battlefield) wait together and resolve before it, those that copy that spell
first (Echoes of Eternity), then those that copy every spell you control
(Ulalek, which doubles the copies there are), then the rest, so a copy of
every triggered ability (Ulalek again) finds the others still waiting. Then
the copies resolve, then the spell. A copy of a permanent spell enters as a
token copy, with its own "when it enters" abilities. Copies of the spell,
and copies of abilities, are each capped at COPY_CAP for one spell: Ulalek
copies the other Ulalek triggers waiting too, so with Echoes of Eternity and
the mana to pay each time the copies double without end, as in a real game.

A token copy or clone copies your best permanent of the types it may copy:
a milestone card first, then the highest mana value, then the most power.
A clone is cast only when there is something to copy. The legend rule keeps
the card over a token copy, and the newer of two tokens; a copy made "except
it isn't legendary" is left alone."""

from __future__ import annotations

from goldfish.cards.model import Effect
from goldfish.engine.constants import TOKEN_CID
from goldfish.engine.events import Ctx
from goldfish.engine.permanent import Permanent

COPY_CAP = 64  # copies for one spell: enough for any real board, and it keeps a runaway loop bounded


class Copies:
    """Spell copies, token copies, clones and the legend rule."""

    # --- the spell being cast ---------------------------------------------------------------------

    def _do_copy_spell(self, e: Effect, ctx: Ctx | None) -> None:
        if self.casting is None:
            return
        if e.scope == "all":
            self.stack_copies = 2 * self.stack_copies + 1  # every spell: the original and the copies so far
        elif ctx is not None and ctx.subject == self.casting:
            self.stack_copies += 1
        self.stack_copies = min(self.stack_copies, COPY_CAP)

    def _do_copy_abilities(self, e: Effect, ctx: Ctx | None) -> None:
        """A copy of each triggered ability still waiting to resolve (Ulalek),
        up to COPY_CAP copies for the spell being cast."""
        waiting = list(self.pending)[:max(0, COPY_CAP - self.ability_copies)]
        self.ability_copies += len(waiting)
        for trig, c in waiting:
            self.pending.append((trig, Ctx(c.source, c.subject, c.player, c.you, c.amount, c.counter)))

    def _order_cast_triggers(self) -> None:
        """Those that copy the spell first, then those that copy every spell, then the rest."""
        def rank(item) -> int:
            kinds = [(e.kind, e.scope) for e in item[0].effects]
            if ("copy_spell", "that") in kinds:
                return 0
            return 1 if ("copy_spell", "all") in kinds else 2
        if len(self.pending) > 1:
            items = sorted(self.pending, key=rank)
            self.pending.clear()
            self.pending.extend(items)

    # --- token copies -----------------------------------------------------------------------------

    def token_copy(self, cid: int, haste: bool = False, nonlegendary: bool = False, until: str = "") -> Permanent | None:
        """A token that is a copy of a card: it enters and its own entering
        abilities happen. None when the battlefield is full (BOARD_CAP)."""
        if not self._room_for_token():
            return None
        perm = self.enter(cid, card=TOKEN_CID, haste=haste, nonlegendary=nonlegendary)
        self._entry_effects(perm)
        if until:
            self.leave_at_end.append((perm, until))
        return perm

    def _do_copy_token(self, e: Effect, ctx: Ctx | None) -> None:
        src = self._copy_source(e, ctx)
        if src is None:
            return
        kinds = src.kinds if src.cid < 0 else self.prep.kinds[src.cid]
        for _ in range(self._amount(e.n, e.count, ctx) * self._token_times(kinds)):
            if src.cid < 0:  # a copy of a plain token
                made = self._make_creature_tokens(1, src.power, src.kinds - {"creature", "token"}, src.haste or e.haste,
                                                  keywords=src.keywords, toxic=src.toxic, mana=src.mana, toughness=src.toughness)
                if e.until:
                    self.leave_at_end.extend((p, e.until) for p in made)
            else:
                self.token_copy(src.cid, e.haste, e.nonlegendary, e.until)

    def _copy_source(self, e: Effect, ctx: Ctx | None) -> Permanent | None:
        source = ctx.source if ctx is not None else None
        if e.scope == "self":
            return source
        if e.scope == "equipped":
            return source.attached_to if source is not None else None
        if e.scope == "that" and ctx is not None and isinstance(ctx.subject, Permanent):
            return ctx.subject
        return self.copy_target(e.types or frozenset({"creature"}), legendary_ok=e.nonlegendary)

    def copy_target(self, types: frozenset[str], legendary_ok: bool = False, exclude: Permanent | None = None) -> Permanent | None:
        """Your best permanent of these types to copy (see the module
        docstring); a legendary one only when the copy will not be legendary."""
        named = frozenset().union(*self.prep.milestone_cids) if self.prep.milestone_cids else frozenset()
        best, best_key = None, None
        for p in self.battlefield:
            if p is exclude or p.cid < 0 or p.is_land:
                continue
            kinds = self.prep.kinds[p.cid]
            if "permanent" not in types and not kinds & types:
                continue
            if "legendary" in kinds and ("nonlegendary" in types or not legendary_ok):
                continue
            c = self.cards[p.cid]
            key = (p.cid in named, c.mana_value, self.prep.power[p.cid])
            if best_key is None or key > best_key:
                best, best_key = p, key
        return best

    # --- clones -----------------------------------------------------------------------------------

    def _enter_clone(self, cid: int) -> Permanent | None:
        """A clone enters as a copy of your best permanent it may copy; with
        none, it goes to the graveyard."""
        cl = self.prep.clone[cid]
        target = self.copy_target(cl.types, legendary_ok=cl.nonlegendary)
        if target is None:
            self.to_graveyard(cid)
            return None
        perm = self.enter(target.cid, card=cid, nonlegendary=cl.nonlegendary)
        if cl.plus_counters:
            perm.counters += cl.plus_counters
        return perm

    # --- the legend rule and the end step ---------------------------------------------------------

    def _legend_rule(self, perm: Permanent) -> None:
        if perm.nonlegendary or perm.cid < 0 or not self.cards[perm.cid].legendary:
            return
        others = [p for p in self.battlefield if p is not perm and p.cid == perm.cid and not p.nonlegendary]
        for other in others:
            gone = other if (other.token or not perm.token) else perm
            if gone in self.battlefield:
                self.leave_battlefield(gone)

    def _leave_at_end(self) -> None:
        """Tokens made "sacrifice it (or exile it) at the beginning of the next end step"."""
        if not self.leave_at_end:
            return
        due, self.leave_at_end = self.leave_at_end, []
        for perm, how in due:
            if perm in self.battlefield:
                if how == "sacrifice":
                    self.leave_battlefield(perm)
                else:
                    self.exile_permanent(perm)
