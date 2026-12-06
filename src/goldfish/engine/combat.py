"""Combat with nobody blocking: power, keywords, equipment, and attacking.

After the main phase, every creature that can attack does: untapped, without
summoning sickness (or with haste), not a defender, with power above 0.
Targets are declared first: in order of power, each attacker picks the
opponent closest to losing to its kind of damage, counting the attackers
already sent there. Then "whenever you attack" and "whenever this attacks"
triggers resolve (tokens they make "tapped and attacking" join the attack),
then each attacker deals its damage (twice with double strike), with its
combat damage triggers. Equipment is attached before combat with mana left
over from casting."""

from __future__ import annotations

from goldfish.cards.model import Boost
from goldfish.engine.constants import KILL_LOSE_EFFECT
from goldfish.engine.opponents import Opponent
from goldfish.engine.permanent import Permanent


class Combat:
    """Combat with nobody blocking: power, keywords, equipment, and attacking."""

    # --- what a creature is and can do -------------------------------------------------

    def is_creature(self, p: Permanent) -> bool:
        return "creature" in p.kinds if p.cid < 0 else self.cards[p.cid].creature and not p.is_land

    def _creatures(self) -> list[Permanent]:
        return [p for p in self.battlefield if self.is_creature(p)]

    def _haste_granted(self) -> bool:
        return any(p.cid >= 0 and self.prep.grants_haste[p.cid] for p in self.battlefield)

    def has_haste(self, cid: int) -> bool:
        return self.prep.haste[cid] or self._haste_granted()

    def can_attack(self, p: Permanent) -> bool:
        if p.tapped or not self.is_creature(p):
            return False
        if p.cid >= 0 and not self.prep.can_attack[p.cid]:
            return False
        return not p.sick or (p.haste if p.cid < 0 else self.prep.haste[p.cid]) or self._haste_granted() or self._given_haste(p)

    def _given_haste(self, p: Permanent) -> bool:
        """Haste from an Equipment or Aura attached to it, or a bonus that covers it (Swiftfoot Boots)."""
        kinds = p.kinds if p.cid < 0 else self.prep.kinds[p.cid]
        return any("haste" in b.keywords and self._boost_applies(b, source, p, kinds) for b, source in self._active_boosts())

    def _could_attack_with_haste(self, p: Permanent) -> bool:
        """Kept out of combat only by summoning sickness."""
        return self.is_creature(p) and not p.tapped and (p.cid < 0 or self.prep.can_attack[p.cid])

    def base_power(self, cid: int) -> int:
        rule = self.prep.power_rule[cid]
        if not rule:
            return self.prep.power[cid]
        if rule == "hand":
            return len(self.hand)
        if rule == "graveyard":
            return len(self.graveyard)
        if rule == "graveyard_creatures":
            return sum(1 for c in self.graveyard if self.cards[c].creature)
        if rule == "lands":
            return sum(1 for p in self.battlefield if p.is_land)
        kind = {"creatures": "creature", "artifacts": "artifact"}[rule]
        return sum(1 for p in self.battlefield if kind in (p.kinds if p.cid < 0 else self.prep.kinds[p.cid]))

    # --- power, toughness and keyword bonuses -------------------------------------------

    def _active_boosts(self) -> list[tuple[Boost, Permanent | None]]:
        out = []
        for p in self.battlefield:
            if p.cid < 0:
                continue
            for b in self.prep.boosts[p.cid]:
                if b.scope in ("equipped", "enchanted") and p.attached_to is None:
                    continue
                out.append((b, p))
        return out + self.temp_boosts

    def _boost_applies(self, b: Boost, source: Permanent | None, target: Permanent, kinds: frozenset[str]) -> bool:
        if b.scope in ("equipped", "enchanted"):
            return source.attached_to is target
        if b.scope == "self":
            return source is target
        if b.scope == "tokens" and not target.token:
            return False
        if b.scope == "others" and source is target:
            return False
        return not b.subtypes or bool(kinds & b.subtypes)

    def power_of(self, p: Permanent, boosts=None) -> int:
        if boosts is None:
            boosts = self._active_boosts()
        kinds = p.kinds if p.cid < 0 else self.prep.kinds[p.cid]
        power = (p.power if p.cid < 0 or p.power else self.base_power(p.cid)) + p.counters
        for b, source in boosts:
            if self._boost_applies(b, source, p, kinds):
                power += b.power
        return power

    def toughness_of(self, p: Permanent, boosts=None) -> int:
        """Its toughness with counters and every bonus that applies. A token
        made before its toughness was recorded counts its power, at least 1."""
        if boosts is None:
            boosts = self._active_boosts()
        if p.cid >= 0:
            body = self.cards[p.cid].body
            base = body.toughness if body is not None and body.toughness is not None else self.base_power(p.cid)
        else:
            base = p.toughness if p.toughness is not None else max(1, p.power)
        kinds = p.kinds if p.cid < 0 else self.prep.kinds[p.cid]
        return base + p.counters + sum(b.toughness for b, source in boosts if b.toughness and self._boost_applies(b, source, p, kinds))

    def _lethal_toughness(self) -> None:
        """A creature whose toughness a bonus took to 0 or less dies (Skullclamp on a 1/1)."""
        boosts = self._active_boosts()
        for p in [p for p in self._creatures() if self.toughness_of(p, boosts) <= 0]:
            if p in self.battlefield:
                self.leave_battlefield(p)

    def _clamp(self) -> bool:
        """Skullclamp: equip it to a creature token its bonus kills, for the
        cards its "dies" trigger draws. Never a card. True when it was used."""
        boosts = None
        for q in self.battlefield:
            if q.cid < 0 or not self.prep.clamp[q.cid]:
                continue
            clamp = next(b for b in self.prep.boosts[q.cid] if b.scope == "equipped" and b.toughness < 0)
            if boosts is None:
                boosts = self._active_boosts()
            victims = [p for p in self._creatures() if p.token and p is not q.attached_to
                       and self.toughness_of(p, boosts) + clamp.toughness <= 0]
            if not victims or not self.pay(clamp.equip, keep_treasure=True):
                continue
            q.attached_to = min(victims, key=lambda p: (self.power_of(p, boosts), p.sick is False))
            self._lethal_toughness()
            return True
        return False

    def _traits(self, p: Permanent, boosts) -> tuple[bool, int, bool, int, int]:
        """(infect, strikes, lifelink, toxic, poisonous) with every bonus that applies."""
        if p.cid < 0:
            keywords, toxic, poisonous = set(p.keywords), p.toxic, p.poisonous
        else:
            cid = p.cid
            keywords = {w for w, on in (("infect", self.prep.infect[cid]), ("double strike", self.prep.strikes[cid] == 2),
                                        ("lifelink", self.prep.lifelink[cid])) if on}
            toxic, poisonous = self.prep.toxic[cid], self.prep.poisonous[cid]
        kinds = p.kinds if p.cid < 0 else self.prep.kinds[p.cid]
        for b, source in boosts:
            if (b.keywords or b.toxic or b.poisonous) and self._boost_applies(b, source, p, kinds):
                keywords |= b.keywords
                toxic += b.toxic
                poisonous += b.poisonous
        return "infect" in keywords, 2 if "double strike" in keywords else 1, "lifelink" in keywords, toxic, poisonous

    def boost_for_card(self, cid: int) -> int:
        """Anthem bonus a card would get if it entered now (it is not the source of any)."""
        kinds = self.prep.kinds[cid]
        return sum(b.power for b, _ in self._active_boosts()
                   if b.scope in ("all", "others") and (not b.subtypes or kinds & b.subtypes))

    # --- attaching Equipment and Auras --------------------------------------------------

    def _best_creature(self) -> Permanent | None:
        """The creature to put an Equipment, Aura or bonus on: one that can
        attack now first, then the most powerful, then a commander."""
        creatures = self._creatures()
        if not creatures:
            return None
        boosts = self._active_boosts()
        return max(creatures, key=lambda p: (self.can_attack(p), self.power_of(p, boosts), p.card in self.prep.commanders, -p.cid))

    def attach(self, equipment: Permanent) -> None:
        equipment.attached_to = self._best_creature()

    def _equip_all(self) -> None:
        """Attach each unattached Equipment, paying its equip cost from mana left over.
        Equipment that gives haste goes to the strongest creature that only
        summoning sickness keeps home, and moves there from one that no longer needs it."""
        for p in list(self.battlefield):
            if p.cid < 0:
                continue
            boosts = [b for b in self.prep.boosts[p.cid] if b.scope == "equipped"]
            if not boosts:
                continue
            if any("haste" in b.keywords for b in boosts):
                self._equip_for_haste(p, boosts[0].equip)
                continue
            if p.attached_to is not None:
                continue
            target = self._best_creature()
            if target is None:
                return
            if self.pay(boosts[0].equip, keep_treasure=True):
                p.attached_to = target
                if boosts[0].toughness < 0:
                    self._lethal_toughness()  # Skullclamp on a 1/1

    def _equip_for_haste(self, equipment: Permanent, cost) -> None:
        held = equipment.attached_to
        if held is not None and held in self.battlefield and held.sick:
            return  # already giving haste where it is needed
        equipment.attached_to = None
        waiting = [c for c in self._creatures() if c.sick and self._could_attack_with_haste(c) and not self.can_attack(c)]
        if waiting:
            boosts = self._active_boosts()
            target = max(waiting, key=lambda c: (self.power_of(c, boosts), c.card in self.prep.commanders, -c.cid))
            if self.pay(cost, keep_treasure=True):
                equipment.attached_to = target
                return
        equipment.attached_to = held if held in self.battlefield else None
        if equipment.attached_to is None and (target := self._best_creature()) is not None and self.pay(cost, keep_treasure=True):
            equipment.attached_to = target

    # --- the combat step ----------------------------------------------------------------

    def _attackers(self, boosts) -> list[tuple[Permanent, int]]:
        attackers = [(p, self.power_of(p, boosts)) for p in self.battlefield if self.can_attack(p)]
        return sorted(((p, n) for p, n in attackers if n > 0), key=lambda a: -a[1])

    def _declare(self, attackers, boosts, opponents: list[Opponent], play_out: bool = False) -> list[tuple[Permanent, int]]:
        """(attacker, index of the opponent it attacks), playing the damage out
        on copies of the opponents so later attackers go where it is needed.
        play_out: the opponents given are copies already; deal the damage to them."""
        copies = opponents if play_out else [o.copy() for o in opponents]
        plan = []
        for p, power in attackers:
            alive = [i for i, o in enumerate(copies) if o.alive]
            if not alive:
                break
            infect, strikes, _lifelink, toxic, poisonous = self._traits(p, boosts)
            commander = p.card if p.card in self.prep.commanders else None
            i = min(alive, key=lambda j: copies[j].closeness(infect, commander))
            for _ in range(strikes):
                copies[i].combat_damage(power, commander, infect, toxic)
                copies[i].add_poison(poisonous)
            plan.append((p, i))
        return plan

    def _combat_step(self) -> None:
        if self.kill_turn:
            return
        self._fire("combat")
        if self.kill_turn or not self.battlefield:
            return
        self._equip_all()
        self._pump_attackers()
        boosts = self._active_boosts()
        plan = self._declare(self._attackers(boosts), boosts, self.opponents)
        if not plan:
            return
        for p, _ in plan:
            p.tapped = p.attacking = True
        self._fire("attack")
        for p, i in plan:
            self._fire("attacks", subject=p, player=self.opponents[i])
        boosts = self._active_boosts()
        joined = [(p, self.power_of(p, boosts)) for p in self.battlefield if p.attacking and all(p is not q for q, _ in plan)]
        plan += self._declare([(p, n) for p, n in joined if n > 0], boosts, self.opponents)
        # Combat damage is dealt all at once; its triggers resolve after.
        hits = []
        for p, i in plan:
            hits += self._combat_damage(p, self.opponents[i], boosts)
        for o in self.opponents:
            if not o.alive:
                self._check_kill(o.out_by)
        damaged: list[Opponent] = []
        for p, target, power, lost, lifelink, poisonous in hits:
            target.add_poison(poisonous)
            if p.cid < 0 and p.lethal:
                target.lose_game(KILL_LOSE_EFFECT)
            if lost:
                self._fire("opponent_loses_life", player=target, amount=lost)
            if lifelink:
                self.gain_life(power)
            self._fire("combat_damage", subject=p, player=target, amount=power)
            if target not in damaged:
                damaged.append(target)
            if not target.alive:
                self._check_kill(target.out_by)
        for o in damaged:
            self._fire("combat_damage_group", player=o)
        for p in self.battlefield:
            p.attacking = False

    def _combat_damage(self, p: Permanent, target: Opponent, boosts) -> list[tuple]:
        """One attacker's damage to the player it attacks (twice with double
        strike), as hits whose triggers come after all combat damage."""
        if not target.alive or p not in self.battlefield:
            return []
        power = self.power_of(p, boosts)
        if power <= 0:
            return []
        infect, strikes, lifelink, toxic, poisonous = self._traits(p, boosts)
        commander = p.card if p.card in self.prep.commanders else None
        hits = []
        for _ in range(strikes):
            if not target.alive:
                break
            lost = target.combat_damage(power, commander, infect, toxic)
            hits.append((p, target, power, lost, lifelink, poisonous))
        return hits
