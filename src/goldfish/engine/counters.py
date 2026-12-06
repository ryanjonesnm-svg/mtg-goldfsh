"""Counters on your permanents (goldfish.cards.counters): putting them, with
the replacements that add and double them; the counters a creature enters
with, riot and evolve; and doubling the counters a permanent has.

Replacements apply each time counters are put on a permanent, and as it
enters (counters it enters with are put on it): every "that many plus one"
first, then every "twice that many", the order that makes the most. Loyalty
counters count too, so Doubling Season doubles a planeswalker's starting
loyalty and what its plus abilities add. A permanent's own replacement does
not change the counters it enters with (it is not on the battlefield yet).

Riot: the creature enters with a +1/+1 counter, or with haste when it
arrives before combat on your turn with power 3 or more, where one more
attack now is worth more than one more power later. Evolve compares power
and toughness; a token whose toughness was not recorded (one made before
it was) is compared by power alone."""

from __future__ import annotations

from goldfish.cards.effect_model import Effect
from goldfish.engine.events import Ctx
from goldfish.engine.permanent import Permanent

RIOT_HASTE_POWER = 3  # riot takes haste, before combat, from this much power


class Counters:
    """Putting counters, entering counters, riot and evolve."""

    def _perm_kinds(self, p: Permanent) -> frozenset[str]:
        kinds = p.kinds if p.cid < 0 else self.prep.kinds[p.cid]
        return kinds | {"land"} if p.is_land else kinds

    def _more_counters(self, p: Permanent, counter: str, n: int) -> int:
        """How many counters are put on p when an effect puts n there."""
        if n <= 0 or not self.prep.any_counter_replacements:
            return n
        plus, times, kinds = 0, 1, None
        for q in self.battlefield:
            if q.cid < 0:
                continue
            for r in self.prep.counter_replacements[q.cid]:
                if (r.counter and r.counter != counter) or (r.another and q is p):
                    continue
                if r.types:
                    kinds = kinds if kinds is not None else self._perm_kinds(p)
                    if not r.types & kinds:
                        continue
                times *= r.times
                plus += r.plus
        return (n + plus) * times

    def _put_counters(self, p: Permanent, counter: str, n: int) -> None:
        n = self._more_counters(p, counter, n)
        if n <= 0:
            return
        if counter == "+1/+1":
            p.counters += n
        elif counter == "loyalty":
            p.loyalty += n
        else:
            p.add_named(counter, n)
        self._fire("counters", subject=p, amount=n, counter=counter)

    def _entering_counters(self, perm: Permanent) -> None:
        """Counters perm enters with: more from Metallic Mimic and the like,
        riot, then the replacements. It is not on the battlefield yet."""
        if self.is_creature(perm):
            if self.prep.any_entry_counters:
                perm.counters += self._extra_entry_counters(perm)
            if self._has_riot(perm):
                if not self.combat_done and self.power_of(perm) >= RIOT_HASTE_POWER and perm.sick:
                    perm.sick = False
                else:
                    perm.counters += 1
        if perm.counters:
            perm.counters = self._more_counters(perm, "+1/+1", perm.counters)
        if perm.loyalty:
            perm.loyalty = self._more_counters(perm, "loyalty", perm.loyalty)
        if perm.cid >= 0:
            for kind, n in self.prep.etb_named[perm.cid]:  # "enters with three wish counters on it"
                perm.add_named(kind, self._more_counters(perm, kind, self.x_paid if n < 0 else n))  # -1: for each kick

    def _extra_entry_counters(self, perm: Permanent) -> int:
        kinds = self._perm_kinds(perm)
        n = 0
        for q in self.battlefield:
            if q.cid < 0:
                continue
            for e in self.prep.entry_counters[q.cid]:
                if (e.nontoken and perm.token) or (e.types and not e.types & kinds) or e.exclude & kinds:
                    continue
                if e.chosen and self.prep.chosen_type not in kinds:
                    continue
                n += e.n * (sum(1 for r in self.battlefield if e.each in self._perm_kinds(r)) if e.each else 1)
        return n

    def _has_riot(self, perm: Permanent) -> bool:
        if perm.cid >= 0 and self.prep.riot[perm.cid]:
            return True
        if not self.prep.any_riot_grants:
            return False
        kinds = self._perm_kinds(perm)
        for q in self.battlefield:
            if q.cid < 0:
                continue
            for g in self.prep.riot_grants[q.cid]:
                if not (g.nontoken and perm.token) and (not g.types or g.types & kinds):
                    return True
        return False

    def _evolves(self, new, p: Permanent) -> bool:
        """Evolve: what entered is a creature with greater power or toughness than p."""
        if not isinstance(new, Permanent) or new is p or not self.is_creature(new):
            return False
        if self.power_of(new) > self.power_of(p):
            return True
        if new.cid < 0 and new.toughness is None:
            return False  # its toughness is not known
        return self.toughness_of(new) > self.toughness_of(p)

    # --- effects ------------------------------------------------------------------------

    def _do_counters_self(self, e: Effect, ctx: Ctx | None) -> None:
        """On this permanent; with scope "it", on the permanent the trigger
        is about ("whenever a creature enters, put a +1/+1 counter on it")."""
        source = ctx.source if ctx is not None else None
        if e.scope == "it" and ctx is not None and isinstance(ctx.subject, Permanent) and ctx.subject in self.battlefield:
            source = ctx.subject
        if source is not None and source in self.battlefield:
            self._put_counters(source, e.counter, self._amount(e.n, e.count, ctx))

    def _do_plus_counters(self, e: Effect, ctx: Ctx | None) -> None:
        n = self._amount(e.n, e.count, ctx)
        source = ctx.source if ctx is not None else None
        if e.scope in ("all", "others"):
            for p in self._creatures():
                if e.types and not e.types & self._perm_kinds(p):
                    continue  # "each Plant creature you control"
                if not (e.scope == "others" and p is source):
                    self._put_counters(p, "+1/+1", n)
        elif e.scope == "attached":  # "on equipped creature", "on enchanted creature"
            if source is not None and source.attached_to is not None and source.attached_to in self.battlefield:
                self._put_counters(source.attached_to, "+1/+1", n)
        elif e.scope == "that":  # "put a +1/+1 counter on that creature"
            subject = ctx.subject if ctx is not None else None
            if isinstance(subject, Permanent) and subject in self.battlefield:
                self._put_counters(subject, "+1/+1", n)
        elif e.scope == "attacking":
            for p in self._creatures():
                if p.attacking:
                    self._put_counters(p, "+1/+1", n)
        else:
            target = self._best_creature()
            if target is not None:
                self._put_counters(target, "+1/+1", n)

    def _do_double_counters(self, e: Effect, ctx: Ctx | None) -> None:
        """Doubling the counters on a permanent puts that many more on it."""
        source = ctx.source if ctx is not None else None
        if e.scope == "self":
            targets = [source] if source is not None and source in self.battlefield else []
        elif e.scope == "attached":
            on = source.attached_to if source is not None else None
            targets = [on] if on is not None and on in self.battlefield else []
        elif e.scope == "all":
            targets = self._creatures()
        elif e.scope == "any":  # "any number of target permanents"
            targets = list(self.battlefield)
        else:  # one target: the one with the most
            has = [p for p in self.battlefield if p.counters or (not e.counter and (p.named or p.loyalty))]
            targets = [max(has, key=lambda p: (p.counters, self.power_of(p) if self.is_creature(p) else 0))] if has else []
        for p in targets:
            if p.counters:
                self._put_counters(p, "+1/+1", p.counters)
            if not e.counter:  # each kind of counter
                for name in list(p.named or ()):
                    self._put_counters(p, name, p.named[name])
                if p.loyalty > 0:
                    self._put_counters(p, "loyalty", p.loyalty)
