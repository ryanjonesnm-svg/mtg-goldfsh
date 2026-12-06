"""A deck prepared for the hot loop: per card lookups computed once."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from goldfish.cards import roles
from goldfish.cards.effect_model import BUILD_KINDS, KILL_KINDS, CostReduction
from goldfish.cards.model import Activated, Boost, CardModel, Trigger
from goldfish.config.milestones import BATTLEFIELD_TYPES
from goldfish.config.settings import Settings
from goldfish.data.scryfall import normalise_name
from goldfish.deck.model import Deck
from goldfish.engine.combo_ready import PreparedCombo, prepare_combo
from goldfish.engine.constants import MISSING_CID, PRIO_DRAW, PRIO_FREE_RAMP, PRIO_PLAN, PRIO_RAMP, PRIO_REST, ROLE_INDEX
from goldfish.mana.colours import WUBRG

# Abilities worth mana after combat: they win, build toward winning, or draw.
USEFUL_KINDS = KILL_KINDS | BUILD_KINDS | {"draw", "treasure", "land_search"}


@dataclass
class Prepared:
    """A deck plus per card lookups the hot loop needs. Per card lists are
    indexed by card id."""

    deck: Deck
    slots: np.ndarray  # slot -> cid
    landish: list[bool]
    castable: list[bool]
    prio: list[int]
    milestone_cids: list[frozenset[int]]
    combos: list[PreparedCombo | None]  # per milestone: a combo's pieces, requirements and mana
    extra_drops: list[int]
    needed_colours: int
    role_idx: list[int]
    commanders: frozenset[int]
    kinds: list[frozenset[str]]  # card types and subtypes, lower case, and keywords as "kw:deathtouch"
    # combat
    power: list[int]
    power_rule: list[str]
    haste: list[bool]
    can_attack: list[bool]  # a creature that is not a defender
    strikes: list[int]  # 2 with double strike
    infect: list[bool]
    toxic: list[int]
    lifelink: list[bool]
    etb_counters: list[int]
    poisonous: list[int]
    boosts: list[tuple[Boost, ...]]
    grants_haste: list[bool]
    # triggers, abilities and winning
    listeners: dict[str, dict[int, tuple[Trigger, ...]]]  # event -> card id -> its triggers for that event
    cast_self: list[tuple[Trigger, ...]]  # "when you cast this spell"
    abilities: list[tuple[Activated, ...]]  # paid with mana after combat
    pump_abilities: list[tuple[Activated, ...]]  # pumps until end of turn, before combat
    loyalty_abilities: list[tuple[Activated, ...]]
    loyalty: list[int]
    draw_win: list[bool]
    finisher: list[bool]
    x_finisher: list[bool]  # a finisher whose X is the kill: cast with the most X
    devotion: list[dict[int, int]]  # colour bit -> mana symbols of that colour in its cost
    storm: list[bool]  # copied once for each spell cast before it this turn
    reducers: list[tuple[CostReduction, ...]]  # cost reductions a card gives while on the battlefield
    any_reducer: bool
    chosen_type: str | None  # "choose a creature type" as a card enters: the deck's most common creature type


def chosen_creature_type(deck: Deck) -> str | None:
    """The creature type a player names for "choose a creature type" (Herald's
    Horn, Roaming Throne): the one most of the deck's creatures share,
    commanders included."""
    counts: dict[str, int] = {}
    for name, qty in deck.counts.items():
        cid = deck.cid(name)
        c = deck.cards[cid] if cid is not None else None
        if c is not None and c.creature:
            for t in c.subtypes:
                counts[t] = counts.get(t, 0) + qty
    return max(counts, key=lambda t: (counts[t], t)) if counts else None


def prepare(deck: Deck, settings: Settings, slots: list[int] | None = None, missing_ok: bool = False) -> Prepared:
    """missing_ok (used by compare) lets a milestone name a card this deck lacks:
    'cast', 'any' and 'some' milestones count it as never there, and
    'all_on_battlefield' can never complete."""
    cards = deck.cards
    ms_cids, combos, held, plan_cids = _milestone_lookups(deck, settings, missing_ok)
    return Prepared(
        deck=deck,
        slots=np.asarray(slots if slots is not None else deck.library, dtype=np.int32),
        landish=[c.is_land or c.is_mdfc_land for c in cards],
        castable=[bool(c.spells) and c.role not in roles.HELD_ROLES and cid not in held for cid, c in enumerate(cards)],
        prio=[_priority(cid, c, plan_cids) for cid, c in enumerate(cards)],
        milestone_cids=ms_cids,
        combos=combos,
        extra_drops=[sum(e.n for e in c.effects if e.kind == "extra_land_drops") for c in cards],
        needed_colours=deck.identity or WUBRG,
        role_idx=[ROLE_INDEX.get(c.role, ROLE_INDEX[roles.OTHER]) for c in cards],
        commanders=frozenset(deck.commanders),
        kinds=[c.types | c.subtypes | frozenset("kw:" + k for k in c.keywords) for c in cards],
        power=[(c.body.power or 0) if c.body else 0 for c in cards],
        power_rule=[c.body.power_rule if c.body else "" for c in cards],
        haste=[bool(c.body and c.body.haste) for c in cards],
        can_attack=[bool(c.body and not c.body.defender) for c in cards],
        strikes=[2 if c.body and c.body.double_strike else 1 for c in cards],
        infect=[bool(c.body and c.body.infect) for c in cards],
        toxic=[c.body.toxic if c.body else 0 for c in cards],
        lifelink=[bool(c.body and c.body.lifelink) for c in cards],
        etb_counters=[c.body.etb_counters if c.body else 0 for c in cards],
        poisonous=[c.body.poisonous if c.body else 0 for c in cards],
        boosts=[c.boosts for c in cards],
        grants_haste=[c.grants_haste for c in cards],
        listeners=_listeners(cards),
        cast_self=[tuple(t for t in c.triggers if t.event == "cast" and t.source == "self") for c in cards],
        abilities=[tuple(a for a in c.activated if a.loyalty is None and not _pump_only(a) and a.kinds & USEFUL_KINDS)
                   for c in cards],
        pump_abilities=[tuple(a for a in c.activated if a.loyalty is None and _pump_only(a)) for c in cards],
        loyalty_abilities=[tuple(a for a in c.activated if a.loyalty is not None) for c in cards],
        loyalty=[c.loyalty for c in cards],
        draw_win=[c.draw_win for c in cards],
        finisher=[c.finisher for c in cards],
        x_finisher=[c.finisher and not any(e.kind == "pump" for e in c.effects) for c in cards],
        devotion=[_devotion(c) for c in cards],
        storm=[not c.permanent and "storm" in c.keywords and bool(c.effects) for c in cards],
        reducers=[c.cost_reductions for c in cards],
        any_reducer=any(c.cost_reductions for c in cards),
        chosen_type=chosen_creature_type(deck),
    )


def _listeners(cards: list[CardModel]) -> dict[str, dict[int, tuple[Trigger, ...]]]:
    out: dict[str, dict[int, tuple[Trigger, ...]]] = {}
    for cid, c in enumerate(cards):
        for t in c.triggers:
            if t.event == "cast" and t.source == "self":
                continue
            per_card = out.setdefault(t.event, {})
            per_card[cid] = per_card.get(cid, ()) + (t,)
    return out


def _pump_only(a: Activated) -> bool:
    return all(e.kind == "pump" for e in a.effects)


def _devotion(c: CardModel) -> dict[int, int]:
    """Coloured mana symbols in a permanent's cost, per colour (a hybrid
    symbol counts toward each of its colours)."""
    out: dict[int, int] = {}
    cost = c.cost
    if cost is None or not c.permanent:
        return out
    for pip in cost.pips + cost.twobrid:
        for bit in (1, 2, 4, 8, 16):
            if pip & bit:
                out[bit] = out.get(bit, 0) + 1
    return out


def _milestone_lookups(deck: Deck, settings: Settings, missing_ok: bool):
    """Per milestone: its card ids and, for a combo, the prepared combo. Also
    the pieces held in hand for combos, and the cards the plan casts first."""
    cards = deck.cards
    plan_cids: set[int] = set(deck.commanders)
    ms_cids: list[frozenset[int]] = []
    combos: list[PreparedCombo | None] = []
    held: set[int] = set()  # combo pieces a player keeps in hand for the combo
    for ms in settings.milestones:
        cids = set()
        for name in ms.cards:
            cid = find_cid(deck, name)
            if cid is None:
                if not missing_ok:
                    raise ValueError(f"milestone '{ms.id}' names '{name}', which is not in deck '{deck.name}'")
                cids.add(MISSING_CID)
                continue
            cids.add(cid)
            if ms.type in BATTLEFIELD_TYPES and not cards[cid].permanent and not cards[cid].is_land:
                raise ValueError(f"milestone '{ms.id}': '{name}' is not a permanent, so it can never be on the battlefield")
        hand = set()
        if ms.type == "combo":
            for name in ms.hand_pieces:
                cid = find_cid(deck, name)
                if cid is not None and cid not in deck.commanders:
                    hand.add(cid)
            held |= hand
        ms_cids.append(frozenset(cids))
        combos.append(prepare_combo(deck, ms, find_cid) if ms.type == "combo" else None)
        if ms.type != "mana_available":
            plan_cids |= cids - hand
    return ms_cids, combos, held, plan_cids


def _priority(cid: int, c: CardModel, plan_cids: set[int]) -> int:
    if cid in plan_cids or c.role == roles.PAYOFF:
        return PRIO_PLAN
    if c.role == roles.MANA_ROCK and _free_ramp(c):
        return PRIO_FREE_RAMP
    if c.role in roles.RAMP_ROLES:
        return PRIO_RAMP
    if c.role in (roles.CARD_DRAW, roles.TUTOR):
        return PRIO_DRAW
    return PRIO_REST


def find_cid(deck: Deck, name: str) -> int | None:
    """The card with this name, or with a face of this name, ignoring case and punctuation."""
    cid = deck.cid(name)
    if cid is not None:
        return cid
    key = normalise_name(name)
    for i, c in enumerate(deck.cards):
        if normalise_name(c.name) == key or any(normalise_name(s.name) == key for s in c.spells):
            return i
    return None


def _free_ramp(c: CardModel) -> bool:
    """A rock that pays for itself the turn it lands (Sol Ring), cast before anything."""
    if c.mana is None or c.etb_tapped or c.mana.sacrifice or c.cost is None:
        return False
    return (c.mana.base_output >= c.cost.min_total and c.mana.base_output >= 2) or c.cost.min_total == 0
