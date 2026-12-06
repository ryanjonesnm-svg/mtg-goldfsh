"""A deck prepared for the hot loop: per card lookups computed once."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from goldfish.cards import roles
from goldfish.cards.board_mana import BoardMana, ManaBonus, ManaGrant, SacOutlet
from goldfish.cards.effect_model import BUILD_KINDS, CHOSEN_TYPE, KILL_KINDS, CostReduction, Effect
from goldfish.cards.model import Activated, Boost, CardModel, Trigger
from goldfish.config.milestones import BATTLEFIELD_TYPES
from goldfish.config.settings import Settings
from goldfish.data.scryfall import normalise_name
from goldfish.deck.model import Deck
from goldfish.engine.combo_ready import PreparedCombo, prepare_combo
from goldfish.engine.constants import MISSING_CID, PRIO_DRAW, PRIO_FREE_RAMP, PRIO_PLAN, PRIO_RAMP, PRIO_REST, ROLE_INDEX
from goldfish.mana.colours import COLOUR_BITS, WUBRG, B, G, R, U, W
from goldfish.mana.sources import ManaOption, make_profile

# Abilities worth mana after combat: they win, build toward winning, or draw.
USEFUL_KINDS = KILL_KINDS | BUILD_KINDS | {"draw", "treasure", "land_search", "dig", "impulse", "scry", "surveil"}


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
    x_sink: list[bool]  # an X that does something else (draws, counters): cast last, with the most X
    etb_counters_rule: list[str]  # enters with X +1/+1 counters: the rule for X
    play_from: list[frozenset[str]]  # playing cards from the top of the library or the graveyard (goldfish.cards.play_from)
    any_play_from: bool
    cycling: list  # (cost, kind) or None: cycling and landcycling from hand (goldfish.cards.cycling)
    trigger_doublers: list  # TriggerDoubler tuples (goldfish.cards.doubling)
    token_doublers: list  # TokenDoubler tuples
    any_trigger_doublers: bool
    any_token_doublers: bool
    counter_replacements: list  # CounterReplacement tuples (goldfish.cards.counters)
    entry_counters: list  # EntryCounters tuples
    riot_grants: list  # RiotGrant tuples
    riot: list[bool]  # the card has riot
    etb_named: list  # (kind, how many) of other counters each card enters with
    grave_target: list  # a spell that only returns a card from the graveyard: its regrow Effect (cast only with a target)
    reanimates: bool  # something in the deck returns cards from the graveyard to the battlefield
    grave_cast: list  # GraveCast or None: cast from the graveyard (goldfish.cards.graveyard)
    grave_abilities: list  # GraveAbility tuples: unearth, embalm, eternalize, encore
    any_grave_cast: bool
    any_grave_abilities: bool
    any_counter_replacements: bool
    any_entry_counters: bool
    any_riot_grants: bool
    clone: list  # Clone or None (goldfish.cards.copies)
    any_cycling: bool
    devotion: list[dict[int, int]]  # colour bit -> mana symbols of that colour in its cost
    storm: list[bool]  # copied once for each spell cast before it this turn
    reducers: list[tuple[CostReduction, ...]]  # cost reductions a card gives while on the battlefield
    any_reducer: bool
    chosen_type: str | None  # "choose a creature type" as a card enters: the deck's most common creature type
    # mana worked out from the board (goldfish.engine.mana_pool)
    board_mana: list[tuple[BoardMana, ...]]  # a nonland card's own (a land's are on its face)
    mana_grants: list[tuple[ManaGrant, ...]]
    sac_outlets: list[tuple[SacOutlet, ...]]  # mana for sacrificing a token (Ashnod's Altar)
    hand_mana: list  # a ManaProfile for each card exiled from your hand for mana (Simian Spirit Guide), else None
    any_hand_mana: bool
    imprint_mana: list[bool]  # Chrome Mox
    self_reduction: list  # SelfReduction or None: its own spell costs less (The Great Henge)
    clamp: list[bool]  # an Equipment that kills a small creature for a "dies" trigger (Skullclamp)
    any_clamp: bool
    discard_land: list[bool]  # Mox Diamond
    mana_bonuses: list[tuple[ManaBonus, ...]]  # the chosen colour already filled in
    no_untap: list[bool]
    alt_pay: list[str]  # delve, convoke or improvise (goldfish.engine.alt_costs)
    affinity: list[str]  # the type "affinity for" counts
    enchant_land: list[frozenset[str] | None]
    dynamic_mana: bool  # any of the above in the deck: the pool is worked out from the board
    spend_limited: bool  # some mana in the deck pays only for some spells
    chosen_colour: int  # "choose a color" as a card enters: the colour the deck's costs ask for most
    colour_rank: tuple[int, ...]  # the deck's colours, the one its costs ask for most first


def _every_effect(c: CardModel):
    """A card's effects: as it resolves or enters, in its triggers and in its abilities."""
    yield from c.effects
    for t in c.triggers:
        yield from t.effects
    for a in c.activated:
        yield from a.effects


def _grave_target(c: CardModel) -> Effect | None:
    """A spell whose effects all return cards from the graveyard (Reanimate,
    Regrowth), or a reanimation Aura (Animate Dead): the return, so it is
    cast only with a card to return."""
    aura = next((e for e in c.effects if e.kind == "regrow" and e.scope == "attach"), None)
    if aura is not None:
        return aura
    if c.permanent or not c.effects or any(e.kind != "regrow" for e in c.effects):
        return None
    return c.effects[0]


def _clamp(c: CardModel) -> bool:
    """Skullclamp: an Equipment whose bonus lowers toughness, with a trigger
    when the creature it is on dies."""
    return (any(b.scope == "equipped" and b.toughness < 0 and b.equip is not None for b in c.boosts)
            and any(t.event == "dies" and t.source == "equipped" for t in c.triggers))


def chosen_colour(deck: Deck) -> int:
    """The colour a player names for "choose a color" (Utopia Sprawl): the one
    the most coloured mana symbols in the deck's costs ask for."""
    return colour_rank(deck)[0]


def colour_rank(deck: Deck) -> tuple[int, ...]:
    """The deck's colours, the one its costs ask for most first (all five
    for a colourless deck)."""
    counts = dict.fromkeys(COLOUR_BITS, 0)
    for name, qty in deck.counts.items():
        cid = deck.cid(name)
        c = deck.cards[cid] if cid is not None else None
        if c is None or c.cost is None:
            continue
        for pip in c.cost.pips:
            if pip in counts:
                counts[pip] += qty
    allowed = [b for b in COLOUR_BITS if b & (deck.identity or WUBRG)]
    return tuple(sorted(allowed, key=lambda b: (-counts[b], b))) or (COLOUR_BITS[-1],)


COLOUR_WORDS = ((W, "white"), (U, "blue"), (B, "black"), (R, "red"), (G, "green"))


def colour_words(c: CardModel) -> frozenset[str]:
    """A card's colours as words for matching ("whenever you cast a colorless
    spell", "a multicolored spell"). Lands have none."""
    if c.is_land:
        return frozenset()
    words = {w for bit, w in COLOUR_WORDS if c.colours & bit}
    n = len(words)
    words.add("colorless" if n == 0 else "monocolored" if n == 1 else "multicolored")
    return frozenset(words)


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
    chosen = chosen_creature_type(deck)
    colour = chosen_colour(deck)
    faces_board = [b for c in cards for lf in c.lands for b in lf.board_mana]
    board_all = faces_board + [b for c in cards for b in c.board_mana]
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
        kinds=[c.types | c.subtypes | frozenset("kw:" + k for k in c.keywords) | colour_words(c)
               | (frozenset({chosen}) if c.is_chosen_type and chosen else frozenset()) for c in cards],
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
        boosts=[_named_type(c.boosts, chosen) for c in cards],
        grants_haste=[c.grants_haste for c in cards],
        listeners=_listeners(cards, chosen),
        cast_self=[tuple(t for t in c.triggers if t.event == "cast" and t.source == "self") for c in cards],
        abilities=[tuple(a for a in c.activated if a.loyalty is None and not _pump_only(a) and a.kinds & USEFUL_KINDS)
                   for c in cards],
        pump_abilities=[tuple(a for a in c.activated if a.loyalty is None and _pump_only(a)) for c in cards],
        loyalty_abilities=[tuple(a for a in c.activated if a.loyalty is not None) for c in cards],
        loyalty=[c.loyalty for c in cards],
        draw_win=[c.draw_win for c in cards],
        finisher=[c.finisher for c in cards],
        x_finisher=[c.finisher and not any(e.kind == "pump" for e in c.effects) for c in cards],
        x_sink=[c.x_sink for c in cards],
        etb_counters_rule=[c.body.etb_counters_rule if c.body else "" for c in cards],
        play_from=[c.play_from for c in cards],
        any_play_from=any(c.play_from for c in cards),
        cycling=[c.cycling for c in cards],
        any_cycling=any(c.cycling is not None for c in cards),
        trigger_doublers=[c.trigger_doublers for c in cards],
        token_doublers=[c.token_doublers for c in cards],
        any_trigger_doublers=any(c.trigger_doublers for c in cards),
        any_token_doublers=any(c.token_doublers for c in cards),
        counter_replacements=[c.counter_replacements for c in cards],
        entry_counters=[c.entry_counters for c in cards],
        riot_grants=[c.riot_grants for c in cards],
        riot=["riot" in c.keywords for c in cards],
        etb_named=[c.etb_named for c in cards],
        grave_target=[_grave_target(c) for c in cards],
        grave_cast=[c.grave_cast for c in cards],
        grave_abilities=[c.grave_abilities for c in cards],
        any_grave_cast=any(c.grave_cast is not None for c in cards),
        any_grave_abilities=any(c.grave_abilities for c in cards),
        reanimates=any(e.kind == "regrow" and e.dest == "battlefield" for c in cards for e in _every_effect(c)),
        any_counter_replacements=any(c.counter_replacements for c in cards),
        any_entry_counters=any(c.entry_counters for c in cards),
        any_riot_grants=any(c.riot_grants for c in cards),
        clone=[c.clone for c in cards],
        devotion=[_devotion(c) for c in cards],
        storm=[not c.permanent and "storm" in c.keywords and bool(c.effects) for c in cards],
        reducers=[c.cost_reductions for c in cards],
        any_reducer=any(c.cost_reductions for c in cards),
        chosen_type=chosen,
        board_mana=[() if c.is_land else c.board_mana for c in cards],
        mana_grants=[c.mana_grants for c in cards],
        sac_outlets=[c.sac_outlets for c in cards],
        hand_mana=[make_profile([ManaOption(0, c.hand_mana)], sacrifice=True) if c.hand_mana else None for c in cards],
        any_hand_mana=any(c.hand_mana for c in cards),
        imprint_mana=[c.imprint_mana for c in cards],
        self_reduction=[c.self_reduction for c in cards],
        clamp=[_clamp(c) for c in cards],
        any_clamp=any(_clamp(c) for c in cards),
        discard_land=[c.discard_land for c in cards],
        mana_bonuses=[tuple(replace(b, units=(colour,), chosen_colour=False) if b.chosen_colour else b for b in c.mana_bonuses)
                      for c in cards],
        no_untap=[c.no_untap for c in cards],
        alt_pay=[c.alt_pay for c in cards],
        affinity=[c.affinity for c in cards],
        enchant_land=[c.enchant_land for c in cards],
        dynamic_mana=bool(board_all) or any(c.mana_grants or c.mana_bonuses or c.sac_outlets for c in cards),
        spend_limited=any(b.spend is not None for b in board_all),
        chosen_colour=colour,
        colour_rank=colour_rank(deck),
    )


def _named_type(boosts: tuple[Boost, ...], chosen: str | None) -> tuple[Boost, ...]:
    """Bonuses for "the chosen type", made a bonus for the deck's most common creature type."""
    out = []
    for b in boosts:
        if CHOSEN_TYPE in b.subtypes:
            if chosen is None:
                continue
            b = replace(b, subtypes=frozenset({chosen}))
        out.append(b)
    return tuple(out)


def _listeners(cards: list[CardModel], chosen: str | None) -> dict[str, dict[int, tuple[Trigger, ...]]]:
    out: dict[str, dict[int, tuple[Trigger, ...]]] = {}
    for cid, c in enumerate(cards):
        for t in c.triggers:
            if t.event == "cast" and t.source == "self":
                continue
            if CHOSEN_TYPE in t.requires:  # "of the chosen type": the deck's most common creature type
                if chosen is None:
                    continue
                t = replace(t, requires=(t.requires - {CHOSEN_TYPE}) | {chosen})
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
