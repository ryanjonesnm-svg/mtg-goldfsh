"""Handlers for the effects that win games: damage and life loss, life,
poison and proliferate, milling, losing and winning the game, tokens,
counters, pumps until end of turn, and Approach of the Second Sun.

Each takes the effect and its Ctx (None for a spell). Aimed effects go at the
player the trigger names when the card says "that player", otherwise at the
opponent closest to losing to that kind of effect; "loses the game" goes at
the opponent furthest from losing, where it saves the most turns."""

from __future__ import annotations

from goldfish.cards.effect_model import Effect
from goldfish.cards.model import Boost
from goldfish.engine.constants import KILL_ALT_WIN, KILL_DRAIN, KILL_LOSE_EFFECT, KILL_MILL, KILL_POISON, POISON_TO_LOSE
from goldfish.engine.events import Ctx
from goldfish.engine.opponents import Opponent


class KillEffects:
    """Effect handlers for winning the game."""

    def _aim(self, e: Effect, ctx: Ctx | None, key) -> Opponent | None:
        """The opponent an aimed effect hits: the one the trigger names, or
        the one alive with the lowest key."""
        if e.that and ctx is not None and ctx.player is not None:
            return ctx.player if ctx.player.alive else None
        alive = [o for o in self.opponents if o.alive]
        return min(alive, key=key) if alive else None

    def _aimed_at_you(self, e: Effect, ctx: Ctx | None) -> bool:
        return e.that and ctx is not None and ctx.you

    # --- life ---------------------------------------------------------------------------

    def _do_damage_each(self, e: Effect, ctx: Ctx | None) -> None:
        self.damage_each(self._amount(e.n, e.count, ctx), e.self_too)

    def _do_damage_one(self, e: Effect, ctx: Ctx | None) -> None:
        n = self._amount(e.n, e.count, ctx)
        if self._aimed_at_you(e, ctx):
            self.life -= n
            return
        target = self._aim(e, ctx, lambda o: o.life)
        if target is not None:
            self._opponent_loses(target, n, KILL_DRAIN)
            self._check_kill(KILL_DRAIN)

    def _do_gain_life(self, e: Effect, ctx: Ctx | None) -> None:
        self.gain_life(self._amount(e.n, e.count, ctx))

    def _do_lose_life(self, e: Effect, ctx: Ctx | None) -> None:
        self.life -= self._amount(e.n, e.count, ctx)

    # --- poison -------------------------------------------------------------------------

    def _do_poison_each(self, e: Effect, ctx: Ctx | None) -> None:
        n = self._amount(e.n, e.count, ctx)
        for o in self.opponents:
            o.add_poison(n)
        self._check_kill(KILL_POISON)

    def _do_poison_one(self, e: Effect, ctx: Ctx | None) -> None:
        if self._aimed_at_you(e, ctx):
            return  # your own poison is not tracked: a goldfish never loses
        target = self._aim(e, ctx, lambda o: POISON_TO_LOSE - o.poison)
        if target is not None:
            target.add_poison(self._amount(e.n, e.count, ctx))
            self._check_kill(KILL_POISON)

    def _do_proliferate(self, e: Effect, ctx: Ctx | None) -> None:
        """Every opponent with poison gets one more, and every permanent of
        yours with counters gets one more of each kind."""
        for _ in range(max(1, e.n)):
            for o in self.opponents:
                if o.poison > 0:
                    o.add_poison(1)
            self._check_kill(KILL_POISON)
            for p in list(self.battlefield):
                if p.counters > 0:
                    self._put_counters(p, "+1/+1", 1)
                if p.named:
                    for name in list(p.named):
                        if p.named[name] > 0:
                            self._put_counters(p, name, 1)
                if p.loyalty > 0:
                    p.loyalty += 1
            self._fire("proliferate")

    # --- libraries ----------------------------------------------------------------------

    def _do_mill_each(self, e: Effect, ctx: Ctx | None) -> None:
        for o in self.opponents:
            o.mill(self._amount(e.n, e.count, ctx, o))

    def _do_mill_one(self, e: Effect, ctx: Ctx | None) -> None:
        if self._aimed_at_you(e, ctx):
            return  # milling yourself is not modelled
        target = self._aim(e, ctx, lambda o: o.library)
        if target is not None:
            target.mill(self._amount(e.n, e.count, ctx, target))

    def _do_opponents_draw(self, e: Effect, ctx: Ctx | None) -> None:
        n = self._amount(e.n, e.count, ctx)
        for o in self.opponents:
            self._opponent_draws(o, n)

    def _opponent_draws(self, o: Opponent, n: int) -> None:
        for _ in range(n):
            if not o.alive:
                return
            if o.draw(1):
                self._fire("opponent_draws", player=o)
            else:
                self._check_kill(KILL_MILL)

    # --- losing and winning -------------------------------------------------------------

    def _do_lose_game(self, e: Effect, ctx: Ctx | None) -> None:
        if e.scope == "each":
            for o in self.opponents:
                o.lose_game(KILL_LOSE_EFFECT)
        elif not self._aimed_at_you(e, ctx):
            target = self._aim(e, ctx, lambda o: -o.closeness(False, None))
            if target is not None:
                target.lose_game(KILL_LOSE_EFFECT)
        self._check_kill(KILL_LOSE_EFFECT)

    def _do_win_game(self, e: Effect, ctx: Ctx | None) -> None:
        self.win_game(KILL_ALT_WIN)

    def _do_approach(self, e: Effect, ctx: Ctx | None) -> None:
        """Approach of the Second Sun: wins when cast from hand and another
        copy (this card, cast before) was cast this game; otherwise it goes
        seventh from the top of the library and you gain 7 life."""
        cid = self.resolving
        if self.cast_from_hand and self.cast_count.get(cid, 0) >= 2:
            self.win_game(KILL_ALT_WIN)
            return
        self.library.insert(max(0, len(self.library) - 6), cid)
        self.moved_on_resolve = True
        self.gain_life(7)

    # --- the board ----------------------------------------------------------------------

    def _do_tokens(self, e: Effect, ctx: Ctx | None) -> None:
        self.create_creature_tokens(self._amount(e.n, e.count, ctx), e.power, e.types, e.haste, keywords=e.keywords,
                                    toxic=e.toxic, attacking=e.attacking, poisonous=e.poisonous, lethal=e.lethal)

    def _do_counters_self(self, e: Effect, ctx: Ctx | None) -> None:
        source = ctx.source if ctx is not None else None
        if source is not None and source in self.battlefield:
            self._put_counters(source, e.counter, self._amount(e.n, e.count, ctx))

    def _do_plus_counters(self, e: Effect, ctx: Ctx | None) -> None:
        n = self._amount(e.n, e.count, ctx)
        source = ctx.source if ctx is not None else None
        if e.scope in ("all", "others"):
            for p in self._creatures():
                if not (e.scope == "others" and p is source):
                    self._put_counters(p, "+1/+1", n)
        else:
            target = self._best_creature()
            if target is not None:
                self._put_counters(target, "+1/+1", n)

    def _put_counters(self, p, counter: str, n: int) -> None:
        if n <= 0:
            return
        if counter == "+1/+1":
            p.counters += n
        else:
            p.add_named(counter, n)
        self._fire("counters", subject=p, amount=n, counter=counter)

    def _do_pump(self, e: Effect, ctx: Ctx | None) -> None:
        """A bonus until end of turn (cleared at cleanup)."""
        for boost, holder in self._pump_boosts(e, ctx):
            self.temp_boosts.append((boost, holder))

    def _pump_boosts(self, e: Effect, ctx: Ctx | None, extra_creature: bool = False):
        """The (Boost, holder) pairs a pump gives now. holder is the creature
        for a one creature bonus, else the source (or None for a spell)."""
        x = self._amount(e.n, e.count, ctx) + (1 if extra_creature and e.count == "control:creature" else 0) if e.count else 0
        power = x if e.power < 0 else e.power
        toughness = x if e.toughness < 0 else e.toughness
        source = ctx.source if ctx is not None else None
        if e.scope in ("all", "others"):
            return [(Boost(power, toughness, e.scope, subtypes=e.types, keywords=e.keywords, toxic=e.toxic), source)]
        target = source if e.scope == "self" else self._best_creature()
        if target is None:
            return []
        return [(Boost(power, toughness, "self", keywords=e.keywords, toxic=e.toxic), target)]

    # --- what the effects above call ----------------------------------------------------

    def _opponent_loses(self, o: Opponent, n: int, how: int) -> None:
        lost = o.lose_life(n, how)
        if lost:
            self._fire("opponent_loses_life", player=o, amount=lost)
