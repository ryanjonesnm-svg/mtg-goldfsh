"""Doublers (goldfish.cards.doubling): how many times a triggered ability
triggers, and how many tokens an effect makes.

A triggered ability triggers once, plus once for each doubler on the
battlefield that fits it: Panharmonicon when an artifact or creature entering
set it off, Roaming Throne when it is an ability of another creature of the
chosen type, Echoes of Eternity when it is an ability of another colorless
permanent or a colorless spell's own "when you cast it". A permanent's own
"when it enters" abilities count, and so do a land's.

Token doublers multiply: Doubling Season and Parallel Lives make four times
as many. A copy of a permanent spell becomes a token as it resolves rather
than being made by an effect, so token doublers leave it alone (as the rules
do)."""

from __future__ import annotations

from goldfish.cards.doubling import TriggerDoubler
from goldfish.engine.permanent import Permanent

CAUSE_EVENTS = {"enters": ("enters",), "dies": ("dies",), "attacks": ("attacks", "attack"), "cast": ("cast",)}


class Doubling:
    """Trigger doublers and token doublers."""

    def _trigger_times(self, owner: Permanent | None, event: str, subject, spell: int | None = None) -> int:
        """How many times an ability triggers. owner: the permanent whose
        ability it is, or None for a spell's own "when you cast it" (spell is
        then the card)."""
        if not self.prep.any_trigger_doublers:
            return 1
        n = 1
        for dp in self.battlefield:
            if dp.cid < 0:
                continue
            for d in self.prep.trigger_doublers[dp.cid]:
                if self._doubles(d, dp, owner, event, subject, spell):
                    n += 1
        return n

    def _doubles(self, d: TriggerDoubler, dp: Permanent, owner: Permanent | None, event: str, subject, spell) -> bool:  # noqa: PLR0911
        if d.cause:
            if owner is None or event not in CAUSE_EVENTS[d.cause]:
                return False
            return not d.cause_types or bool(self._subject_kinds(subject) & d.cause_types)
        if owner is None:
            return d.spells and spell is not None and "colorless" in self.prep.kinds[spell]
        if d.equipped:
            return dp.attached_to is owner
        if d.another and owner is dp:
            return False
        kinds = owner.kinds if owner.cid < 0 else self.prep.kinds[owner.cid]
        if d.source_types and not kinds & d.source_types:
            return False
        if d.chosen and self.prep.chosen_type not in kinds:
            return False
        if d.colorless and "colorless" not in kinds:
            return False
        if d.legendary and "legendary" not in kinds:
            return False
        return d.max_power < 0 or self.power_of(owner, self._active_boosts()) <= d.max_power

    def _subject_kinds(self, subject) -> frozenset[str]:
        if isinstance(subject, Permanent):
            kinds = subject.kinds if subject.cid < 0 else self.prep.kinds[subject.cid]
            return kinds | {"land"} if subject.is_land else kinds
        if isinstance(subject, int):
            return self.prep.kinds[subject]
        return frozenset({"creature"})  # "whenever you attack": creatures attacking

    def _token_times(self, kinds: frozenset[str]) -> int:
        """How many tokens an effect makes for each one it says, given the
        tokens' types (creature, artifact)."""
        if not self.prep.any_token_doublers:
            return 1
        n = 1
        for p in self.battlefield:
            if p.cid >= 0:
                for d in self.prep.token_doublers[p.cid]:
                    if not d.types or d.types & kinds:
                        n *= d.times
        return n
