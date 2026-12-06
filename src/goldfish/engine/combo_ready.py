"""Combo milestones: what each combo needs, prepared once per deck, and the
check, every main phase, of whether it can go off now.

A combo is ready when every piece is in a zone Commander Spellbook allows for
it (a battlefield piece still in hand or the command zone may be cast now, at
its cost), every requirement read from Spellbook's card states and
prerequisites holds, and this turn's mana pays, in one go, for the pieces
still to be cast plus the combo's own mana. Paid through the exact matcher,
never a mana count."""

from __future__ import annotations

from dataclasses import dataclass

from goldfish.config.milestones import Milestone
from goldfish.deck.model import Deck
from goldfish.mana.cost import Cost, add_costs, parse_cost
from goldfish.mana.payment import can_cast

CARD_REQUIREMENTS = ("unsick", "power", "counters", "untapped")


@dataclass(frozen=True)
class PreparedPiece:
    cid: int
    zones: str  # letters H B C G E L
    in_hand_for_exile: bool  # exiled by another piece as it enters: in hand counts as in exile


@dataclass(frozen=True)
class PreparedRequirement:
    kind: str
    cid: int = -1  # the piece, for CARD_REQUIREMENTS
    n: int = 0
    what: frozenset[str] = frozenset()
    extra: bool = False


@dataclass(frozen=True)
class PreparedCombo:
    pieces: tuple[PreparedPiece, ...]
    cost: Cost | None  # the combo's own mana
    requirements: tuple[PreparedRequirement, ...]
    piece_cids: frozenset[int]


def prepare_combo(deck: Deck, ms: Milestone, find_cid) -> PreparedCombo:
    """A combo milestone's pieces and requirements as card ids. A hand-written
    combo (no Spellbook detail) uses its hand_pieces from hand and the rest
    from the battlefield."""
    pieces = []
    if ms.combo is None:
        hand = {find_cid(deck, n) for n in ms.hand_pieces}
        for name in ms.cards:
            cid = find_cid(deck, name)
            if cid is not None:
                pieces.append(PreparedPiece(cid, "H" if cid in hand and cid not in deck.commanders else "B", False))
        reqs: list[PreparedRequirement] = []
    else:
        for p in ms.combo.pieces:
            cid = find_cid(deck, p.name)
            if cid is not None:
                pieces.append(PreparedPiece(cid, p.zones, bool(p.exiled_by)))
        reqs = []
        for r in ms.combo.requirements:
            cid = find_cid(deck, r.card) if r.card else -1
            if r.kind in CARD_REQUIREMENTS and cid is None:
                continue
            reqs.append(PreparedRequirement(r.kind, cid if cid is not None else -1, r.n, frozenset(r.what), r.extra))
    return PreparedCombo(tuple(pieces), parse_cost(ms.mana_needed), tuple(reqs), frozenset(p.cid for p in pieces))


class ComboReadiness:
    """Whether a combo milestone can go off now."""

    def _combo_ready(self, k: int, srcs) -> bool:
        combo = self.prep.combos[k]
        on_bf: dict = {}  # cid -> a permanent, one without summoning sickness when there are copies
        for p in self.battlefield:
            if p.cid >= 0 and (p.cid not in on_bf or (on_bf[p.cid].sick and not p.sick)):
                on_bf[p.cid] = p
        costs = [combo.cost]
        entering: list[int] = []
        for piece in combo.pieces:
            if piece.cid in on_bf and "B" in piece.zones:
                continue
            if self._in_allowed_zone(piece):
                continue
            card = self.cards[piece.cid]
            if "B" in piece.zones and (piece.cid in self.hand or piece.cid in self.command_zone) and card.spells:
                cost = card.spells[0].cost
                costs.append(cost.reduced(self.reduction(piece.cid)) if cost is not None else None)
                entering.append(piece.cid)
                continue
            return False
        untapped: set[int] = set()
        for req in combo.requirements:
            if not self._requirement_met(req, combo, on_bf, entering):
                return False
            if req.kind == "untapped":
                untapped.add(req.cid)
        if untapped:
            srcs = [p.mana for p in self.battlefield if p.mana is not None and not p.tapped and not p.sick and p.cid not in untapped]
        total = add_costs(costs)
        return total is None or can_cast(total, srcs, self.floating)

    def _in_allowed_zone(self, piece: PreparedPiece) -> bool:
        cid, zones = piece.cid, piece.zones
        if "H" in zones and cid in self.hand:
            return True
        if "C" in zones and cid in self.command_zone:
            return True
        if "G" in zones and cid in self.graveyard:
            return True
        if "E" in zones and (cid in self.exile or (piece.in_hand_for_exile and cid in self.hand)):
            return True
        return "L" in zones and cid in self.library

    def _requirement_met(self, req: PreparedRequirement, combo: PreparedCombo, on_bf: dict, entering: list[int]) -> bool:
        k = req.kind
        if k in CARD_REQUIREMENTS:
            return self._card_requirement_met(req, on_bf.get(req.cid), req.cid in entering)
        if k == "control":
            return self._count_matching(req.what, combo.piece_cids if req.extra else frozenset(), entering) >= req.n
        if k == "creature_power":
            return any(self.power_of(p) >= req.n for p in self._creatures())
        if k == "attacker":
            return any(self.can_attack(p) for p in self._creatures())
        if k == "creature_mana":
            return sum(1 for p in self._creatures() if not p.tapped and not p.sick) >= req.n
        if k == "commander_unsick":
            return any(p.cid in self.prep.commanders and not p.sick for p in self.battlefield)
        return self._game_requirement_met(req, combo)

    def _card_requirement_met(self, req: PreparedRequirement, perm, entering: bool) -> bool:
        cid = req.cid
        if perm is None and not entering:
            return False
        if req.kind == "unsick":
            return (perm is not None and not perm.sick) or self.has_haste(cid)
        if req.kind == "power":
            if perm is not None:
                return self.power_of(perm) >= req.n
            return self.base_power(cid) + self.prep.etb_counters[cid] + self.boost_for_card(cid) >= req.n
        if req.kind == "counters":
            return (perm.counters if perm is not None else self.prep.etb_counters[cid]) >= req.n
        if perm is not None:  # untapped
            return not perm.tapped
        return not self.cards[cid].etb_tapped

    def _game_requirement_met(self, req: PreparedRequirement, combo: PreparedCombo) -> bool:
        k = req.kind
        alive = [o for o in self.opponents if o.alive]
        if k == "life":
            return self.life >= req.n
        if k in ("life_vs_opponent", "more_life", "highest_life"):
            if not alive:
                return True
            if k == "life_vs_opponent":
                return self.life >= min(o.life for o in alive)
            if k == "more_life":
                return self.life > min(o.life for o in alive)
            return self.life >= max(o.life for o in alive)
        if k == "opponents":
            return len(alive) >= req.n
        if k == "hand":
            return sum(1 for c in self.hand if c not in combo.piece_cids and (not req.what or self.prep.kinds[c] & req.what)) >= req.n
        if k == "land_in_hand":
            return any(self.prep.landish[c] for c in self.hand)
        if k == "library":
            return bool(self.library)
        if k == "land_drop":
            return getattr(self, "land_drops_left", 0) > 0
        raise ValueError(f"unknown combo requirement {k!r}")

    def _count_matching(self, what: frozenset[str], exclude: frozenset[int], entering: list[int]) -> int:
        n = 0
        for p in self.battlefield:
            if p.cid in exclude:
                continue
            kinds = p.kinds if p.cid < 0 else self.prep.kinds[p.cid]
            if "permanent" in what or kinds & what or (p.is_land and "land" in what):
                n += 1
        for cid in entering:
            if cid not in exclude and ("permanent" in what or self.prep.kinds[cid] & what):
                n += 1
        return n
