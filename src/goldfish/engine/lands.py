"""Choosing and playing lands: entering tapped, fetching, bouncing."""

from __future__ import annotations

from goldfish.cards.model import LandFace, LandFilter
from goldfish.engine.card_flow import ZONE_RANK
from goldfish.engine.events import Ctx
from goldfish.engine.permanent import Permanent


class LandPlay:
    """Choosing and playing lands: entering tapped, fetching, bouncing."""

    def _etb_untapped(self, lf: LandFace, exclude_hand_cid=None) -> bool:
        kind = lf.etb[0]
        if kind == "untapped":
            return True
        if kind == "tapped":
            return False
        if kind == "min_other_lands":
            return self.lands_on_battlefield() >= lf.etb[1]
        if kind == "max_other_lands":
            return self.lands_on_battlefield() <= lf.etb[1]
        if kind == "min_basic_lands":
            return sum(1 for p in self.battlefield if p.is_land and p.face is not None and p.face.basic) >= lf.etb[1]
        if kind == "control_type":
            return any(p.is_land and p.face is not None and p.face.subtypes & lf.etb[1] for p in self.battlefield)
        if kind == "min_type":  # "three or more other Islands"
            n, types = lf.etb[1]
            return sum(1 for p in self.battlefield if p.is_land and p.face is not None and p.face.subtypes & types) >= n
        if kind == "reveal_type":
            skipped = False
            for c in self.hand:
                if c == exclude_hand_cid and not skipped:
                    skipped = True
                    continue
                card = self.cards[c]
                if card.is_land and any(f.subtypes & lf.etb[1] for f in card.lands):
                    return True
            return False
        if kind == "opponents":
            return self.settings.game == "multiplayer"
        if kind == "legendary_creature":
            return any(p.cid >= 0 and self.cards[p.cid].legendary and self.cards[p.cid].creature for p in self.battlefield)
        return False

    def _colour_counts(self):
        counts = {}
        for bit in (1, 2, 4, 8, 16):
            if self.prep.needed_colours & bit:
                counts[bit] = 0
        for p in self.battlefield:
            if p.mana is not None and not p.mana.sacrifice:  # a Treasure or Spawn is spent once
                for bit in counts:
                    if p.mana.all_mask & bit:
                        counts[bit] += 1
        return counts

    def _scarcity(self, mask: int, counts) -> tuple:
        useful = [counts[b] for b in counts if mask & b]
        if not useful:
            return (99, 0)
        return (min(useful), -len(useful))

    def _land_matches(self, cid, filt: LandFilter) -> bool:
        c = self.cards[cid]
        if not c.is_land:
            return False
        if filt.basic_only and "basic" not in c.types:
            return False
        if filt.subtypes:
            return any(f.subtypes & filt.subtypes for f in c.lands)
        return True

    def _best_land_in_library(self, filt: LandFilter, counts=None):
        counts = counts if counts is not None else self._colour_counts()
        best = None
        best_key = None
        seen = set()
        for cid in self.library:
            if cid in seen:
                continue
            seen.add(cid)
            if not self._land_matches(cid, filt):
                continue
            c = self.cards[cid]
            lf = c.lands[0]
            mask = lf.mana.all_mask if lf.mana else 0
            key = (self._scarcity(mask, counts), not self._etb_untapped(lf), cid)
            if best_key is None or key < best_key:
                best, best_key = cid, key
        return best

    def _land_outcome(self, cid, face_idx, counts):
        """(enters untapped, mana profile, fetch target) for playing this land now."""
        lf = self.cards[cid].lands[face_idx]
        if lf.fetch is not None:
            filt, tapped = lf.fetch
            target = self._best_land_in_library(filt, counts)
            if target is None:
                return False, None, None
            tlf = self.cards[target].lands[0]
            if lf.fetch_untap and self.lands_on_battlefield() + 1 >= lf.fetch_untap:
                return True, tlf.mana, target  # Fabled Passage: it untaps the land
            return (not tapped) and self._etb_untapped(tlf), tlf.mana, target
        return self._etb_untapped(lf, exclude_hand_cid=cid), lf.mana, None

    def choose_land(self, hand_only: bool = False):
        """(card, face, zone): untapped if it lets us cast something this
        turn, else tapped; among equals one from outside the hand first
        (goldfish.engine.card_flow), then the land producing the colour we
        have fewest sources of. hand_only: "put a land card from your hand"."""
        normal = [(c, "hand") for c in dict.fromkeys(self.hand) if self.cards[c].is_land]
        if not hand_only:
            normal += self.elsewhere(lands=True)
        pool = normal or [(c, "hand") for c in dict.fromkeys(self.hand) if self.cards[c].is_mdfc_land]
        if not pool:
            return None
        counts = self._colour_counts()
        srcs, _ = self.pool()
        spells = [c for c in dict.fromkeys(self.hand + self.command_zone) if self.prep.castable[c]]
        now = {c for c in spells if self._castable_face(c, srcs, self.floating) is not None}
        options = []
        for cid, zone in pool:
            for fi in range(len(self.cards[cid].lands)):
                untapped, mana, _target = self._land_outcome(cid, fi, counts)
                mask = mana.all_mask if mana else 0
                enables = False
                if untapped and mana is not None:
                    with_land = srcs + [mana]
                    enables = any(c not in now and self._castable_face(c, with_land, self.floating) is not None for c in spells)
                options.append((cid, fi, untapped, enables, self._scarcity(mask, counts), ZONE_RANK[zone], zone))
        enablers = [o for o in options if o[2] and o[3]]
        tapped = [o for o in options if not o[2]]
        group = enablers or tapped or options
        best = min(group, key=lambda o: (o[5], o[4], o[0], o[1]))
        return best[0], best[1], best[6]

    def play_land(self, cid, face_idx, zone: str = "hand") -> None:
        self.take_from(cid, zone)
        self.put_land(cid, face_idx)

    def put_land(self, cid, face_idx=0, force_tapped=False) -> None:
        lf = self.cards[cid].lands[face_idx]
        if lf.fetch is not None:
            filt, tapped = lf.fetch
            target = self._best_land_in_library(filt)
            if target is None:
                perm = Permanent(cid, tapped=True, is_land=True, face=lf)
                self.battlefield.append(perm)
                self._fire("enters", subject=perm)
                return
            self.library.remove(target)
            self.shuffle_library()
            self.to_graveyard(cid)  # sacrificed to fetch
            self.put_land(target, 0, force_tapped=tapped)
            if lf.fetch_untap and self.lands_on_battlefield() >= lf.fetch_untap:
                for p in reversed(self.battlefield):
                    if p.cid == target:
                        p.tapped = False  # "then if you control four or more lands, untap that land"
                        break
            return
        untapped = (not force_tapped) and self._etb_untapped(lf)
        perm = Permanent(cid, tapped=not untapped, mana=lf.mana, is_land=True, face=lf)
        if lf.bounce:
            others = [p for p in self.battlefield if p.is_land]
            self.battlefield.append(perm)
            if others:
                back = min(others, key=lambda p: (not p.tapped, (p.mana.all_mask.bit_count() if p.mana else 0), p.cid))
                if not back.tapped and back.mana is not None and back.mana.kind == "simple":
                    # Tap it for mana in response to the trigger.
                    self.floating.append(back.mana.simple_mask)
                self.battlefield.remove(back)
                self.hand.append(back.cid)
                self._fire("enters", subject=perm)
                self._land_effects(perm, lf)
            else:
                self.battlefield.remove(perm)
                self.hand.append(cid)
            return
        self.battlefield.append(perm)
        self._fire("enters", subject=perm)
        self._land_effects(perm, lf)

    def _land_effects(self, perm: Permanent, lf: LandFace) -> None:
        """What a land does as it enters ("when it enters, scry 1")."""
        if lf.effects:
            for _ in range(self._trigger_times(perm, "enters", perm)):
                ctx = Ctx(perm)
                for e in lf.effects:
                    self._apply(e, ctx)
