"""Triggered abilities: events, the triggers they set off, and resolving them.

The engine calls _fire when something happens (a step begins, a creature
attacks, you gain life, an opponent draws). Each permanent of yours whose
trigger matches queues it, and the queue resolves first in, first out, before
play goes on. A trigger's effects can fire more events; those queue behind,
so a loop (Sanguine Bond with Exquisite Blood) runs without recursion until
the opponents are out or TRIGGER_BUDGET triggers have resolved this turn.

Events nobody in the deck listens for cost one dictionary lookup."""

from __future__ import annotations

from collections import deque

from goldfish.cards.effect_model import Effect, Trigger
from goldfish.engine.constants import TRIGGER_BUDGET
from goldfish.engine.permanent import Permanent


class Ctx:
    """What an effect needs to know about why it happens. source: the
    permanent whose trigger or ability it is (None for a spell). subject: the
    permanent or card id the event is about. player: the opponent the event
    names ("that player"); you: the player it names is you. amount: "that
    much". counter: the kind of counter an event put."""

    __slots__ = ("source", "subject", "player", "you", "amount", "counter")

    def __init__(self, source=None, subject=None, player=None, you=False, amount=0, counter=""):
        self.source = source
        self.subject = subject
        self.player = player
        self.you = you
        self.amount = amount
        self.counter = counter


class Events:
    """Firing events and resolving the triggers they set off."""

    def _reset_events(self) -> None:
        self.pending: deque = deque()
        self.draining = False
        self.trigger_budget = TRIGGER_BUDGET
        self.fired_once: set[tuple[int, int]] = set()

    def _fire(self, event: str, subject=None, player=None, you=False, amount=0, counter="", gone: Permanent | None = None) -> None:
        """Queue every matching trigger, then resolve the queue (unless it is
        already being resolved further up). gone: a permanent that has just
        left the battlefield and still sees its own trigger ("when it dies")."""
        listeners = self.prep.listeners.get(event)
        if not listeners or self.kill_turn:
            return
        perms = self.battlefield if gone is None else self.battlefield + [gone]
        doubled = self.prep.any_trigger_doublers
        for p in list(perms):
            if p.cid < 0:
                continue
            trigs = listeners.get(p.cid)
            if not trigs:
                continue
            for trig in trigs:
                if (trig.counter and counter and trig.counter != counter) or not self._matches(trig, p, subject, player):
                    continue
                if trig.once:
                    key = (id(p), id(trig))
                    if key in self.fired_once:
                        continue
                    self.fired_once.add(key)
                if doubled:
                    for _ in range(self._trigger_times(p, event, subject) - 1):
                        self.pending.append((trig, Ctx(p, subject, player, you, amount, counter)))
                self.pending.append((trig, Ctx(p, subject, player, you, amount, counter)))
        if not self.draining:
            self._drain()

    def _fire_cast_self(self, cid: int) -> None:
        """"When you cast this spell" triggers (the card is on the stack, not the battlefield)."""
        for trig in self.prep.cast_self[cid]:
            for _ in range(self._trigger_times(None, "cast", cid, spell=cid)):
                self.pending.append((trig, Ctx(None, cid)))
        if not self.draining:
            self._drain()

    def _matches(self, trig: Trigger, p: Permanent, subject, player) -> bool:
        if trig.event in ("upkeep", "end", "combat", "main", "main2"):
            if trig.whose == "you":
                return player is None
            if trig.whose == "opponent":
                return player is not None
            return True
        if trig.source == "self":
            return not isinstance(subject, Permanent) or subject is p
        if trig.source == "equipped":
            return p.attached_to is not None and subject is p.attached_to
        if trig.another and subject is p:
            return False
        if trig.evolve and not self._evolves(subject, p):
            return False
        if (trig.max_mv >= 0 or trig.min_mv) and isinstance(subject, (Permanent, int)):
            cid = subject.cid if isinstance(subject, Permanent) else subject
            mv = self.cards[cid].mana_value if cid >= 0 else 0  # a token that copies nothing has mana value 0
            if mv < trig.min_mv or (trig.max_mv >= 0 and mv > trig.max_mv):
                return False
        if isinstance(subject, Permanent):
            if trig.nontoken and subject.token:
                return False
            if trig.token_only and not subject.token:
                return False
            kinds = subject.kinds if subject.cid < 0 else self.prep.kinds[subject.cid]
            if subject.is_land:
                kinds = kinds | {"land"}
            if "modified" in trig.filter and self._modified(subject):
                kinds = kinds | {"modified"}
        elif isinstance(subject, int):
            kinds = self.prep.kinds[subject]
        else:
            kinds = frozenset()
        if trig.filter and not kinds & trig.filter:
            return False
        if trig.requires and not trig.requires <= kinds:
            return False
        if trig.min_power and not (isinstance(subject, Permanent) and self.power_of(subject, self._active_boosts()) >= trig.min_power):
            return False
        if trig.max_power >= 0 and not (isinstance(subject, Permanent) and self.power_of(subject, self._active_boosts()) <= trig.max_power):
            return False
        return not (trig.exclude and kinds & trig.exclude)

    def _modified(self, p: Permanent) -> bool:
        """A modified creature: it has counters, or an Equipment or Aura of yours on it."""
        return p.counters > 0 or bool(p.named) or any(q.attached_to is p for q in self.battlefield)

    def _drain(self) -> None:
        self.draining = True
        try:
            while self.pending:
                if self.kill_turn or self.trigger_budget <= 0:
                    self.pending.clear()
                    break
                trig, ctx = self.pending.popleft()
                self.trigger_budget -= 1
                for e in trig.effects:
                    self._apply(e, ctx)
        finally:
            self.draining = False

    def _apply(self, e: Effect, ctx: Ctx | None) -> None:
        """One effect, if its condition holds. Static kinds have no handler."""
        if e.condition is not None and not self._condition_met(e.condition, ctx.source if ctx else None):
            return
        handler = getattr(self, "_do_" + e.kind, None)
        if handler is not None:
            handler(e, ctx)
