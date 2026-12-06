"""Activated abilities and planeswalkers.

Planeswalkers act after casting, before combat: each uses one loyalty
ability. A "you win" or "loses the game" ability comes first when it can be
paid; otherwise a plus (or zero) ability, the one that does most toward
winning; otherwise a minus ability that leaves it alive. A -X ability is not
used.

Abilities paid with mana use what is left after casting. Pumps until end of
turn go before combat, on a creature that is about to attack. Everything else
goes after combat, most useful first: effects that win (damage, poison,
milling, losing the game), then ones that build (tokens, counters, life,
fetching lands), then draws and Treasure. An ability with X uses all the mana
it can. Only an ability that moves toward a win spends Treasure. An ability
that removes +1/+1 counters from a creature (Walking Ballista) is used only
when its damage knocks an opponent out then, as the counters attack every
turn otherwise; other counters (Dragon's Hoard's gold) are spent freely. A card is
sacrificed to its own ability to win or fetch lands at once, and for cards or
tokens once it has nothing better to do (a mana rock: once the hand is out of
spells)."""

from __future__ import annotations

from goldfish.cards.effect_model import BUILD_KINDS, KILL_KINDS, Activated
from goldfish.engine.constants import ABILITY_REPEATS
from goldfish.engine.events import Ctx
from goldfish.engine.finishers import with_x
from goldfish.engine.permanent import Permanent


def _rank(a: Activated) -> int:
    kinds = a.kinds
    if kinds & KILL_KINDS:
        return 0
    if kinds & BUILD_KINDS or "land_search" in kinds:
        return 1
    return 2


class Abilities:
    """Planeswalker loyalty abilities and abilities paid with leftover mana."""

    # --- planeswalkers ------------------------------------------------------------------

    def _loyalty_step(self) -> None:
        for p in list(self.battlefield):
            if self.kill_turn:
                return
            if p.cid < 0 or not self.prep.loyalty_abilities[p.cid] or p not in self.battlefield:
                continue
            ability = self._choose_loyalty(p)
            if ability is None:
                continue
            if ability.loyalty > 0:  # a plus ability puts loyalty counters on it
                self._put_counters(p, "loyalty", ability.loyalty)
            else:
                p.loyalty += ability.loyalty
            ctx = Ctx(p)
            for e in ability.effects:
                self._apply(e, ctx)
            if p.loyalty <= 0 and p in self.battlefield:
                self.leave_battlefield(p)

    def _choose_loyalty(self, p: Permanent) -> Activated | None:
        options = [a for a in self.prep.loyalty_abilities[p.cid] if not a.x and p.loyalty + a.loyalty >= 0]
        wins = [a for a in options if a.kinds & {"win_game", "lose_game"} and self._worth(a, p)]
        if wins:
            return min(wins, key=lambda a: a.loyalty)
        plus = [a for a in options if a.loyalty >= 0]
        if plus:
            return min(plus, key=lambda a: (_rank(a), -a.loyalty))
        safe = [a for a in options if p.loyalty + a.loyalty > 0]
        return min(safe, key=lambda a: (_rank(a), -a.loyalty)) if safe else None

    def _worth(self, a: Activated, p: Permanent) -> bool:
        """Whether any of its effects would happen now (its condition holds)."""
        return any(e.condition is None or self._condition_met(e.condition, p) for e in a.effects)

    # --- abilities paid with mana -------------------------------------------------------

    def _pump_attackers(self) -> None:
        """Pumps until end of turn, with mana left after casting, before combat."""
        if not any(self.can_attack(p) for p in self.battlefield):
            return
        for p in list(self.battlefield):
            if p.cid < 0:
                continue
            for a in self.prep.pump_abilities[p.cid]:
                if any(e.scope == "self" for e in a.effects) and not self.can_attack(p):
                    continue
                if a.tap and self.is_creature(p) and self.can_attack(p):
                    continue  # tapping it would keep it out of the attack
                self._use(p, a)

    def _activate_abilities(self) -> None:
        """Every other ability, after combat, most useful first."""
        if self.kill_turn:
            return
        queue = [(_rank(a), i, p, a) for i, p in enumerate(self.battlefield) if p.cid >= 0 for a in self.prep.abilities[p.cid]]
        for _, _, p, a in sorted(queue, key=lambda q: (q[0], q[1])):
            if self.kill_turn:
                return
            self._use(p, a)

    def _cash_in(self, p: Permanent, a: Activated) -> bool:
        """Whether to sacrifice p for what a does. Winning or fetching lands:
        always. Cards, tokens and the like: a mana source only once the hand
        holds no spell it could cast (Mind Stone), anything else at once."""
        if a.kinds & (KILL_KINDS | {"land_search"}):
            return True
        if p.mana is None and not (p.cid >= 0 and self.prep.board_mana[p.cid]):
            return True
        return not any(self.prep.castable[c] and not self.prep.landish[c] for c in self.hand)

    def _use(self, p: Permanent, a: Activated) -> None:
        """Activate as many times as the ability allows and mana pays for."""
        repeat = 1 if (a.tap or a.x or a.sacrifice or a.bounce or a.once or (a.cost is None and not a.life and not a.remove)) \
            else ABILITY_REPEATS
        for _ in range(repeat):
            if p not in self.battlefield or not self._worth(a, p):
                return
            if a.sacrifice and not self._cash_in(p, a):
                return
            if a.tap and (p.tapped or (self.is_creature(p) and p.sick and not self.has_haste(p.cid))):
                return
            if a.remove and not self._remove_ok(p, a):
                return
            if not self._pay_ability(p, a):
                return
            if a.remove == "+1/+1":
                p.counters -= a.remove_n
            elif a.remove:
                p.named[a.remove] -= a.remove_n
            if a.sacrifice:
                self.leave_battlefield(p)
            elif a.bounce:
                self.return_to_hand(p)
            ctx = Ctx(p)
            for e in a.effects:
                self._apply(e, ctx)
            self.x_paid = 1
            if self.kill_turn:
                return

    def _remove_ok(self, p: Permanent, a: Activated) -> bool:
        """Whether to remove counters from p for a. Other kinds of counter
        are there to be removed (Dragon's Hoard's gold). A +1/+1 counter is
        power the creature attacks with every turn, so it goes only for
        damage that knocks an opponent out now, or to put counters on two or
        more other creatures."""
        have = p.counters if a.remove == "+1/+1" else p.named_count(a.remove)
        if have < a.remove_n:
            return False
        if a.remove != "+1/+1":
            return True
        if any(e.kind == "plus_counters" and e.scope in ("all", "others") for e in a.effects):
            return sum(1 for q in self._creatures() if q is not p) >= 2
        per = sum(e.n for e in a.effects if e.kind in ("damage_one", "damage_each") and not e.counted)
        if not per:
            return False
        alive = [o.life for o in self.opponents if o.alive]
        return bool(alive) and per * (have // a.remove_n) >= min(alive)

    def _pay_ability(self, p: Permanent, a: Activated) -> bool:
        keep = not (a.kinds & KILL_KINDS)
        was_tapped = p.tapped
        if a.tap:
            p.tapped = True  # it cannot also tap for mana toward its own cost
        cost = a.cost
        if cost is not None and a.x:
            x = self._max_x(cost, keep_treasure=keep)
            if x < 1:
                p.tapped = was_tapped
                return False
            cost, self.x_paid = with_x(cost, x), x
        if cost is not None and not self.pay(cost, keep_treasure=keep):
            p.tapped = was_tapped
            return False
        self.life -= a.life
        return True
