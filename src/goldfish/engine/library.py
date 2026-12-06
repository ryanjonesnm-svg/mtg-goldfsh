"""Shuffling, the opening hand and mulligans, drawing and searching."""

from __future__ import annotations

from goldfish.engine.constants import KILL_ALT_WIN


class LibraryAndHand:
    """Shuffling, the opening hand and mulligans, drawing and searching."""

    def _new_order(self):
        perm = self.rng.permutation(len(self.prep.slots))
        return self.prep.slots[perm].tolist()

    def opening_hand(self) -> list[int]:
        stage = 0
        while True:
            order = self._new_order()
            rest = order[7:]
            # London mulligan: draw seven, choose what goes to the bottom, and
            # judge the hand you would actually keep.
            hand, bottom = self._choose_bottom(order[:7], 7 - self.policy.hand_size(stage), stage)
            lands = sum(1 for c in hand if self.prep.landish[c])
            if self.policy.keep(lands, stage, hand, self.cards):
                break
            stage += 1
        self.library = list(reversed(rest))
        for c in bottom:
            self.library.insert(0, c)
        self.mulligans = stage
        self.hand = hand
        self.cards_seen = len(hand)
        self.lands_seen = sum(1 for c in hand if self.prep.landish[c])
        for c in hand:
            self.first_seen.setdefault(c, 1)
        return hand

    def _choose_bottom(self, hand, n, stage):
        hand = list(hand)
        bottom = []
        target = self.policy.target_lands(stage)
        for _ in range(n):
            lands = [c for c in hand if self.prep.landish[c]]
            spells = [c for c in hand if not self.prep.landish[c]]
            if lands and (len(lands) > target or not spells):
                pick = max(lands, key=self._land_badness)
            else:
                pick = max(spells, key=lambda c: (self.cards[c].mana_value, c))
            hand.remove(pick)
            bottom.append(pick)
        return hand, bottom

    def _land_badness(self, cid):
        c = self.cards[cid]
        if c.is_mdfc_land:
            return (3, cid)
        lf = c.lands[0]
        tapped = lf.etb[0] == "tapped"
        colours = (lf.mana.all_mask if lf.mana else 0) & self.prep.needed_colours
        return (2 if tapped else 1, -colours.bit_count(), cid)

    def draw(self, n: int = 1) -> None:
        """Draw n. From an empty library a goldfish does not lose; it wins
        with Laboratory Maniac (or the like) on the battlefield."""
        for _ in range(n):
            if not self.library:
                if any(p.cid >= 0 and self.prep.draw_win[p.cid] for p in self.battlefield):
                    self.win_game(KILL_ALT_WIN)
                return
            c = self.library.pop()
            self.hand.append(c)
            self.first_seen.setdefault(c, max(self.turn, 1))
            self.cards_seen += 1
            if self.prep.landish[c]:
                self.lands_seen += 1
            self._fire("draw", amount=1)

    def _to_hand(self, cid) -> None:
        """A card put into hand by an effect (tutor, land search), not drawn."""
        self.hand.append(cid)
        self.first_seen.setdefault(cid, max(self.turn, 1))

    def shuffle_library(self) -> None:
        if len(self.library) > 1:
            idx = self.rng.permutation(len(self.library))
            lib = self.library
            self.library = [lib[i] for i in idx]

    def search_library(self, pred, dest="hand", tapped=False):
        found = next((c for c in reversed(self.library) if pred(self.cards[c])), None)
        if found is None:
            return None
        self.library.remove(found)
        self.shuffle_library()
        self._deliver(found, dest, tapped)
        return found
