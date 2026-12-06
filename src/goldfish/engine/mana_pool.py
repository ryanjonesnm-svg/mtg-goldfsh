"""The mana pool: your untapped mana sources and what each makes now.

A permanent's printed mana is fixed (its ManaProfile). On top of it come the
abilities worked out from the board (goldfish.cards.board_mana): counted
ones (Gaea's Cradle), ones whose colour the board decides (Reflecting Pool),
ones usable only under a condition (Temple of the False God), and ones whose
mana pays only for some spells (Cavern of Souls), which count only when the
pool is gathered for such a spell. Then what other permanents change:
abilities they give your lands or creatures (Chromatic Lantern, Urborg,
Cryptolith Rite) or an enchanted land (Gift of Paradise), "produces twice as
much" (Mana Reflection), and extra mana each time something is tapped (Wild
Growth, Zendikar Resurgent, Leyline of Abundance). With an altar out
(Ashnod's Altar), each token of a type it takes is also a source sacrificed
for its mana, used once nothing else pays (a token that taps for mana of
its own is left to tap); a card is never sacrificed for it. A card in hand
that is exiled for mana (Simian Spirit Guide) is a source too, used last.
A deck with none of these takes the fast path: each source's printed mana.

Chrome Mox exiles, as it enters, the nonartifact, nonland card in hand the
deck needs least (not a milestone card; the highest mana value) and taps
for any of that card's colours."""

from __future__ import annotations

from goldfish.cards.board_mana import BoardMana, ManaBonus
from goldfish.cards.effect_model import CHOSEN_TYPE
from goldfish.engine.events import Ctx
from goldfish.engine.permanent import Permanent
from goldfish.mana.colours import WUBRG, bits_of
from goldfish.mana.sources import ManaOption, ManaProfile, make_profile, simple_source

CHOSEN_COUNT = "control:" + CHOSEN_TYPE


class HandCard:
    """A card in hand standing in the pool as a mana source (Simian Spirit
    Guide): paying with it exiles it from the hand."""

    __slots__ = ("cid", "card", "tapped")
    token = False

    def __init__(self, cid: int):
        self.cid = self.card = cid
        self.tapped = False
_PROFILES: dict[tuple, ManaProfile | None] = {}
_PROFILE_LIMIT = 200_000


def _profile(options: tuple[ManaOption, ...], sacrifice: bool) -> ManaProfile | None:
    key = (options, sacrifice)
    prof = _PROFILES.get(key, False)
    if prof is False:
        if len(_PROFILES) > _PROFILE_LIMIT:
            _PROFILES.clear()
        prof = _PROFILES[key] = make_profile(options, sacrifice=sacrifice) if options else None
    return prof


class _Layer:
    """What the permanents on the battlefield do to others' mana, gathered once per pool."""

    __slots__ = ("land_grants", "creature_grants", "treasure_grants", "bonuses", "on_land", "times", "sac_outlets")

    def __init__(self):
        self.land_grants: list[tuple[int, ...]] = []
        self.creature_grants: list[tuple[int, ...]] = []
        self.treasure_grants: list[tuple[int, ...]] = []  # Goldspan Dragon: what a Treasure makes instead
        self.bonuses: list[ManaBonus] = []  # scope lands, creatures or permanents
        self.on_land: dict[Permanent, list] = {}  # a land -> the ManaGrants and ManaBonuses of Auras on it
        self.times = 1  # Mana Reflection, Nyxbloom Ancient
        self.sac_outlets: list = []  # Ashnod's Altar


class ManaPool:
    """The untapped mana sources this turn."""

    def pool(self, keep_treasure: bool = False, for_cid: int | None = None, fodder: bool = True):
        """Untapped mana sources and the permanents they are. keep_treasure
        leaves out sources sacrificed for mana (Treasure). for_cid: the spell
        the mana is for, so mana spent only on such spells counts too.
        fodder: tokens an altar may sacrifice and cards in hand exiled for
        mana count (not in the turn's "mana available" measure, which would
        count every token twice over)."""
        if self.prep.dynamic_mana:
            srcs, refs = self._board_pool(keep_treasure, for_cid, fodder)
        else:
            srcs, refs = [], []
            for p in self.battlefield:
                if p.mana is not None and (p.sac_mana or not (p.tapped or p.sick)) and not (keep_treasure and p.mana.sacrifice):
                    srcs.append(p.mana)
                    refs.append(p)
        if fodder and not keep_treasure and self.prep.any_hand_mana:
            hand_mana = self.prep.hand_mana
            for c in self.hand:
                if hand_mana[c] is not None and c != for_cid:
                    srcs.append(hand_mana[c])
                    refs.append(HandCard(c))
        return srcs, refs

    def _imprint(self, perm: Permanent) -> None:
        """Chrome Mox: exile the card in hand the deck needs least among
        nonartifact, nonland cards with a colour; the Mox taps for its colours."""
        options = self._imprint_options()
        if not options:
            perm.mana = None
            return
        named = frozenset().union(*self.prep.milestone_cids) if self.prep.milestone_cids else frozenset()
        pick = max(options, key=lambda c: (c not in named, self.cards[c].mana_value, c))
        self.hand.remove(pick)
        self.exile.append(pick)
        perm.mana = simple_source(self.cards[pick].colours)

    def _imprint_options(self) -> list[int]:
        return [c for c in self.hand if not self.prep.landish[c] and "artifact" not in self.cards[c].types
                and self.cards[c].colours & WUBRG and self.prep.hand_mana[c] is None]

    def land_for_aura(self, cid: int) -> Permanent | None:
        """The land an Aura that enchants a land goes on: one of the types it
        needs, an untapped one first, then one with no Aura yet."""
        need = self.prep.enchant_land[cid]
        lands = [p for p in self.battlefield if p.is_land and (not need or (p.face is not None and p.face.subtypes & need))]
        if not lands:
            return None
        held = {q.attached_to for q in self.battlefield if q.attached_to is not None}
        return min(lands, key=lambda p: (p.tapped, p in held, -(p.mana.all_mask.bit_count() if p.mana else 0)))

    # --- the board ----------------------------------------------------------------------

    def _board_pool(self, keep_treasure: bool, for_cid: int | None, fodder: bool = True):
        layer = self._mana_layer()
        spell = self.cards[for_cid] if for_cid is not None else None
        srcs: list[ManaProfile] = []
        refs: list[Permanent] = []
        altar = fodder and not keep_treasure and bool(layer.sac_outlets)
        for p in self.battlefield:
            if altar and p.token and (prof := self._altar_profile(p, layer)) is not None:
                srcs.append(prof)
                refs.append(p)
                continue
            if (p.tapped or p.sick) and not p.sac_mana:
                continue
            prof = self._mana_of(p, layer, spell)
            if prof is None or (keep_treasure and prof.sacrifice):
                continue
            srcs.append(prof)
            refs.append(p)
        return srcs, refs

    def _altar_profile(self, p: Permanent, layer: _Layer) -> ManaProfile | None:
        """A token sacrificed to an altar: the altar's mana, or its own
        sacrifice ability's (an Eldrazi Spawn, a Treasure). A token whose own
        mana comes from tapping (an Elf token) is left to tap."""
        own: tuple[ManaOption, ...] = ()
        if p.mana is not None:
            if not (p.mana.sacrifice or p.sac_mana):
                return None
            if p.sac_mana or not (p.tapped or p.sick):
                own = tuple(p.mana.options)
        kinds = self._kinds_of(p)
        options = tuple(ManaOption(0, u) for s in layer.sac_outlets if kinds & s.types for u in s.options)
        if not options:
            return None
        return _profile(own + options, True)

    def _mana_layer(self) -> _Layer:
        layer = _Layer()
        prep = self.prep
        for q in self.battlefield:
            if q.cid < 0:
                continue
            layer.sac_outlets.extend(prep.sac_outlets[q.cid])
            for g in prep.mana_grants[q.cid]:
                if g.scope == "lands":
                    layer.land_grants.extend(g.options)
                elif g.scope == "creatures":
                    layer.creature_grants.extend(g.options)
                elif g.scope == "treasures":
                    layer.treasure_grants.extend(g.options)
                elif q.attached_to is not None:
                    layer.on_land.setdefault(q.attached_to, []).append(g)
            for b in prep.mana_bonuses[q.cid]:
                if b.times > 1:
                    layer.times *= b.times
                elif b.scope == "enchanted":
                    if q.attached_to is not None:
                        layer.on_land.setdefault(q.attached_to, []).append(b)
                else:
                    layer.bonuses.append(b)
        return layer

    def _mana_of(self, p: Permanent, layer: _Layer, spell) -> ManaProfile | None:
        """What p makes when tapped now, or None."""
        if p.treasure and layer.treasure_grants:  # the given ability makes more for the same sacrifice
            return _profile(tuple(ManaOption(0, u) for u in layer.treasure_grants), True)
        if p.sac_mana:
            return p.mana  # sacrificed, not tapped: nothing that adds to tapping applies (an Eldrazi Spawn)
        if p.is_land:
            board = p.face.board_mana if p.face is not None else ()
        else:
            board = self.prep.board_mana[p.cid] if p.cid >= 0 else ()
        creature = None
        if not board and not layer.creature_grants and not layer.on_land and layer.times == 1 and not layer.bonuses:
            if not (p.is_land and layer.land_grants):
                return p.mana  # nothing on the board changes it
        options: list[ManaOption] = list(p.mana.options) if p.mana is not None else []
        for bm in board:
            options.extend(self._board_options(bm, p, spell))
        if p.is_land:
            options.extend(ManaOption(0, u) for u in layer.land_grants)
        elif layer.creature_grants:
            creature = self.is_creature(p)
            if creature:
                options.extend(ManaOption(0, u) for u in layer.creature_grants)
        auras = layer.on_land.get(p, ()) if p.is_land else ()
        options.extend(ManaOption(0, g.options[k]) for g in auras if not isinstance(g, ManaBonus) for k in range(len(g.options)))
        if not options:
            return None
        if layer.times > 1:
            options = [ManaOption(o.input, o.units * layer.times) for o in options]
        extra: list[int] = []
        same = 0
        only: list[tuple[int, tuple[int, ...]]] = []  # (the mana it must be tapped for, what it adds)
        for b in list(layer.bonuses) + [b for b in auras if isinstance(b, ManaBonus)]:
            if b.scope == "lands" and not p.is_land:
                continue
            if b.land_type and (p.face is None or b.land_type not in p.face.subtypes):
                continue  # "whenever you tap a Swamp for mana"
            if b.scope == "creatures":
                if creature is None:
                    creature = self.is_creature(p)
                if not creature:
                    continue
            if b.same:
                same += 1
            elif b.only:
                only.append((b.only, b.units))
            else:
                n = self._amount(0, b.count, Ctx(p)) if b.count else 1
                extra.extend(b.units * n)
        if extra or same or only:
            options = [ManaOption(o.input, o.units + tuple(extra) + (_any_of(o.units),) * same + tuple(
                u for mask, units in only if o.units and all(x == mask for x in o.units) for u in units)) for o in options]
        return _profile(tuple(options), p.mana.sacrifice if p.mana is not None else False)

    def _board_options(self, bm: BoardMana, p: Permanent, spell) -> tuple[ManaOption, ...]:
        if bm.condition is not None and not self._condition_met(bm.condition, p):
            return ()
        if bm.spend is not None and (spell is None or not bm.spend.allows(spell.types, spell.subtypes, spell.colours,
                                                                           self.prep.chosen_type)):
            return ()
        if bm.options:
            return bm.options
        if bm.colours:
            mask = self._colour_rule(bm.colours, p, bm.mask)
            if not mask:
                return ()
            if bm.colours == "each_among":
                return (ManaOption(bm.input, tuple(bits_of(mask)), bm.input_pips),)
            return (ManaOption(bm.input, (mask,), bm.input_pips),)
        if bm.count == "devotion:each":  # Nykthos: as much of a colour as your devotion to it
            return tuple(ManaOption(bm.input, (b,) * n, bm.input_pips) for b in bits_of(bm.mask & self.prep.needed_colours)
                         if (n := self._devotion(b)) > 0)
        count = bm.count
        if count == CHOSEN_COUNT:  # Three Tree City: creatures of the deck's most common creature type
            count = "control:" + self.prep.chosen_type if self.prep.chosen_type else ""
        n = self._amount(0, count, Ctx(p)) if count else 0
        if n <= 0:
            return ()
        if bm.one_colour:
            mask = bm.mask & self.prep.needed_colours or bm.mask
            return tuple(ManaOption(bm.input, (b,) * n, bm.input_pips) for b in bits_of(mask))
        return (ManaOption(bm.input, (bm.mask,) * n, bm.input_pips),)

    def _colour_rule(self, rule: str, p: Permanent, fixed: int = 0) -> int:
        if rule == "chosen":  # Coldsteel Heart; a Thriving land makes its own colour (fixed) or the chosen one
            return fixed | next((b for b in self.prep.colour_rank if not b & fixed), 0)
        if rule == "each_among":
            return self._colours_among()
        if rule == "lands":  # any type a land you control could produce, its own other abilities aside
            mask = 0
            for q in self.battlefield:
                if not q.is_land or q is p:
                    continue
                if q.mana is not None:
                    mask |= q.mana.all_mask
                for bm in q.face.board_mana if q.face is not None else ():  # Gaea's Cradle could produce {G}
                    mask |= bm.mask | _any_of(tuple(u for o in bm.options for u in o.units))
            for q in self.battlefield:  # Chromatic Lantern, Urborg
                if q.cid >= 0:
                    for g in self.prep.mana_grants[q.cid]:
                        if g.scope == "lands":
                            mask |= _any_of(tuple(u for o in g.options for u in o))
            return mask
        want = {"legendary"} if rule == "legendary" else None
        mask = 0
        for q in self.battlefield:
            if q.cid < 0:
                continue
            kinds = self.prep.kinds[q.cid]
            if "legendary" in kinds and (want or kinds & {"creature", "planeswalker"}):
                mask |= self.cards[q.cid].colours
        return mask


def _any_of(units: tuple[int, ...]) -> int:
    m = 0
    for u in units:
        m |= u
    return m
