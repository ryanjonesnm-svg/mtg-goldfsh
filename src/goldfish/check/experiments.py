"""Designing and measuring the what-if experiments."""

from __future__ import annotations

import dataclasses

import numpy as np

from goldfish import engine
from goldfish.brackets.speed import first_win_turns
from goldfish.cards import roles
from goldfish.cards.build import build_card_model
from goldfish.cards.model import CardModel
from goldfish.check.thresholds import (
    COLOUR_SCREW_WATCH_PCT,
    EMPTY_HAND_WATCH_PCT,
    LAND_STEPS,
    MEANINGFUL_PP,
    ROLE_SWAP_N,
)
from goldfish.check.variants import (
    TEST_DRAW,
    TEST_ROCK,
    TEST_SPELL,
    experiment_card_model,
)
from goldfish.check.wording import BASIC_FOR, COLOUR_BITS6, COLOUR_NAME, LETTER
from goldfish.compare.paired import paired_metric
from goldfish.config.settings import Settings
from goldfish.data.scryfall import CardIndex
from goldfish.deck.model import Deck
from goldfish.mana.colours import C
from goldfish.report.static import static_stats

FILLER_ORDER = (roles.THREAT, roles.OTHER, roles.PAYOFF, roles.UNCASTABLE, roles.REMOVAL, roles.CARD_DRAW, roles.TUTOR, roles.RITUAL)


@dataclasses.dataclass
class Experiment:
    id: str
    area: str
    title: str
    out: list[int]
    add: list[CardModel]
    why: str = ""


def _protected(deck: Deck, settings: Settings) -> set[int]:
    """Cards the experiments never cut: commanders, milestone cards, and cards
    of a type a count milestone counts."""
    keep = set(deck.commanders)
    for ms in settings.milestones:
        for name in ms.cards:
            cid = engine.find_cid(deck, name)
            if cid is not None:
                keep.add(cid)
        if ms.type == "count_type":
            for cid, c in enumerate(deck.cards):
                if ms.card_type in c.types:
                    keep.add(cid)
    return keep


def colour_demand(deck: Deck) -> dict[int, float]:
    """Pips per source, by colour, over the deck's colour identity (higher means more needed)."""
    st = static_stats(deck)
    out = {}
    identity = deck.identity
    for bit in COLOUR_BITS6:
        if bit == C or identity & bit:
            pips = st["pips"][LETTER[bit]]
            if bit == C and pips == 0:
                continue
            out[bit] = pips / max(1, st["sources"][LETTER[bit]])
    if not out:
        out[C] = 0.0
    return out


def _filler(deck: Deck, slots, protected: set[int]) -> list[int]:
    """One entry per library copy, in the order experiments cut them."""
    order = {r: i for i, r in enumerate(FILLER_ORDER)}
    picks = [c for c in slots if c not in protected and not deck.cards[c].is_land and not deck.cards[c].is_mdfc_land and deck.cards[c].role in order]
    picks.sort(key=lambda c: (order[deck.cards[c].role], -deck.cards[c].mana_value, deck.cards[c].name))
    return picks


def _land_cuts(deck: Deck, slots, protected: set[int], demand: dict[int, float]) -> list[int]:
    rank = {bit: i for i, bit in enumerate(sorted(demand, key=lambda b: demand[b]))}

    def key(c):
        card = deck.cards[c]
        lf = card.lands[0]
        mask = lf.mana.all_mask if lf.mana else 0
        basic = "basic" in card.types
        colour_rank = min((rank.get(b, 99) for b in COLOUR_BITS6 if mask & b), default=99)
        return (0 if basic else 1, colour_rank if basic else 0, 0 if lf.etb[0] == "tapped" else 1, card.name)

    lands = [c for c in slots if deck.cards[c].is_land and c not in protected]
    lands.sort(key=key)
    return lands


def basic_land(index: CardIndex, deck: Deck, bit: int) -> CardModel | None:
    cid = deck.cid(BASIC_FOR[bit])
    if cid is not None:
        return deck.cards[cid]
    lk = index.lookup(BASIC_FOR[bit])
    if lk.record is None:
        return None
    return build_card_model(lk.record, deck.identity)


def card_names(deck_cards, cids) -> list[str]:
    out: dict[str, int] = {}
    for c in cids:
        out[deck_cards[c].name] = out.get(deck_cards[c].name, 0) + 1
    return [f"{n}x {k}" if n > 1 else k for k, n in out.items()]


def design_experiments(deck: Deck, settings: Settings, index: CardIndex, base: dict, focus: int) -> tuple[list[Experiment], list[str]]:
    exps: list[Experiment] = []
    skipped: list[str] = []
    slots = deck.library
    protected = _protected(deck, settings)
    demand = colour_demand(deck)
    filler = _filler(deck, slots, protected)
    land_cuts = _land_cuts(deck, slots, protected, demand)
    top_colour = max(demand, key=lambda b: demand[b])
    add_land = basic_land(index, deck, top_colour)
    spell = experiment_card_model(TEST_SPELL, deck.identity)
    rock = experiment_card_model(TEST_ROCK, deck.identity)

    for step in LAND_STEPS:
        if step > 0:
            if add_land is None:
                skipped.append(f"+{step} lands: no basic land record for {COLOUR_NAME[top_colour]}")
                continue
            if len(filler) < step:
                skipped.append(f"+{step} lands: fewer than {step} spells that are not part of a milestone or ramp to cut")
                continue
            out = filler[:step]
            exps.append(Experiment(f"lands_{step:+d}", "lands", f"{step:+d} land{'s' if step > 1 else ''}", out, [add_land] * step,
                                   f"cut {', '.join(card_names(deck.cards, out))}; add {step} {add_land.name}"))
        else:
            k = -step
            if len(land_cuts) < k:
                skipped.append(f"{step} lands: not enough lands to cut")
                continue
            out = land_cuts[:k]
            exps.append(Experiment(f"lands_{step:+d}", "lands", f"{step:+d} land{'s' if k > 1 else ''}", out, [spell] * k,
                                   f"cut {', '.join(card_names(deck.cards, out))}; add {k} {spell.name}"))

    # Colour: swap basics of the least needed colour for the colour most often
    # missing. Plan spells decide which colour when they are often stuck;
    # otherwise held interaction does (it matters in real games, not in a goldfish).
    plan = base["cscrew_plan"][:, :focus]
    anyc = base["cscrew"][:, :focus]
    plan_pct = 100 * float((plan > 0).any(axis=1).mean())
    any_pct = 100 * float((anyc > 0).any(axis=1).mean())
    cs = plan if plan_pct > COLOUR_SCREW_WATCH_PCT else anyc
    if max(plan_pct, any_pct) > COLOUR_SCREW_WATCH_PCT:
        missing = {bit: float(((cs & bit) > 0).any(axis=1).mean()) for bit in COLOUR_BITS6}
        want = max(missing, key=lambda b: missing[b])
        if missing[want] > 0:
            give_bits = sorted((b for b in demand if b != want), key=lambda b: demand[b])
            basics_out = []
            for b in give_bits:
                cid = deck.cid(BASIC_FOR[b])
                if cid is not None and cid not in protected:
                    basics_out = [cid] * min(2, sum(1 for s in slots if s == cid))
                    if basics_out:
                        break
            target = basic_land(index, deck, want)
            if basics_out and target is not None:
                exps.append(Experiment("colour_swap", "colours", f"Swap {len(basics_out)} {deck.cards[basics_out[0]].name} for {target.name}",
                                       basics_out, [target] * len(basics_out),
                                       f"{COLOUR_NAME[want]} was the missing colour most often"))
            else:
                skipped.append(f"colour swap: no basic lands of another colour to trade for {COLOUR_NAME[want]} sources")

    for role, n in ROLE_SWAP_N.items():
        cands = [c for c in slots if deck.cards[c].role == role and c not in protected]
        cands.sort(key=lambda c: (-deck.cards[c].mana_value, deck.cards[c].name))
        if len(cands) < 1:
            continue
        out = cands[: min(n, len(cands))]
        label = "interaction" if role == roles.REMOVAL else "tutors"
        exps.append(Experiment(f"{role}_for_rocks", role, f"Swap {len(out)} {label} for mana rocks", out, [rock] * len(out),
                               f"cut {', '.join(card_names(deck.cards, out))}; add {len(out)} {rock.name}"))

    stall = base["stall"][:, 1:focus] if focus > 1 else base["stall"][:, :1]
    empty_pct = 100 * float((stall == engine.STALL_EMPTY).mean())
    if empty_pct > EMPTY_HAND_WATCH_PCT:
        if len(filler) >= 2:
            draw = experiment_card_model(TEST_DRAW, deck.identity)
            out = filler[:2]
            exps.append(Experiment("more_draw", "cards", "Swap 2 spells for card draw", out, [draw, draw],
                                   f"cut {', '.join(card_names(deck.cards, out))}; add 2 {draw.name}"))
        else:
            skipped.append("card draw: not enough spells outside milestones and ramp to swap")
    return exps, skipped


def reached_by(turns: np.ndarray, target: int) -> np.ndarray:
    return (turns > 0) & (turns <= target)


def _deck_metrics(ra: dict, rb: dict, settings: Settings, focus: int) -> list[dict]:
    def screw(r, key):
        return (r[key][:, :focus] > 0).any(axis=1)

    rows = [
        ("screw", paired_metric("screw", ra["screwed"], rb["screwed"], True, "%", 100, 1)),
        ("flood", paired_metric("flood", ra["flooded"], rb["flooded"], True, "%", 100, 1)),
        ("colour_plan", paired_metric(f"colour screw on plan spells by T{focus}", screw(ra, "cscrew_plan"), screw(rb, "cscrew_plan"), True, "%", 100, 1)),
        ("colour_any", paired_metric(f"colour screw including held interaction by T{focus}", screw(ra, "cscrew"), screw(rb, "cscrew"), True, "%", 100, 1)),
        ("stalls", paired_metric(f"turns with nothing cast, T1 to T{focus}", (ra["stall"][:, :focus] > 0).sum(axis=1), (rb["stall"][:, :focus] > 0).sum(axis=1), True, "turns", 1, 2)),
        ("spent", paired_metric("mana spent over the horizon", ra["spent"].sum(axis=1), rb["spent"].sum(axis=1), True, "mana", 1, 1)),
    ]
    fa, fb = first_win_turns(ra, settings.milestones), first_win_turns(rb, settings.milestones)
    if fa is not None:
        last = settings.horizon + 1  # no win within the horizon counts as the turn after it
        rows.append(("win_turn", paired_metric(f"average winning turn (no win counts as T{last})", np.minimum(fa, last),
                                               np.minimum(fb, last), True, "turns", 1, 2)))
    out = []
    for key, m in rows:
        m["key"] = key
        m["meaningful"] = bool(m["significant"] and (m["unit"] != "%" or abs(m["diff"]) >= MEANINGFUL_PP))
        out.append(m)
    return out


def measure(exp: Experiment, base: dict, res: dict, settings: Settings, n: int, focus: int, deck_cards) -> dict:
    H = settings.horizon
    rows = []
    for k, ms in enumerate(settings.milestones):
        if ms.auto:
            continue  # combo milestones feed the bracket estimate, not the advice
        ta = base["milestones"][:n, k].astype(int)
        tb = res["milestones"][:, k].astype(int)
        row = {"id": ms.id, "label": ms.label, "target_turn": ms.target_turn}
        if ms.target_turn:
            row["on_track"] = paired_metric(f"reached by T{ms.target_turn}", reached_by(ta, ms.target_turn), reached_by(tb, ms.target_turn), True, "%", 100, 1)
            m = row["on_track"]
            m["meaningful"] = bool(m["significant"] and abs(m["diff"]) >= MEANINGFUL_PP)
        row["turn"] = paired_metric(f"average turn (never counts as {H + 1})", np.where(ta > 0, ta, H + 1), np.where(tb > 0, tb, H + 1), True, "turns", 1, 2)
        rows.append(row)
    base_n = {k: v[:n] for k, v in base.items()}
    return {
        "id": exp.id,
        "area": exp.area,
        "title": exp.title,
        "description": exp.why,
        "cards_out": card_names(deck_cards, exp.out),
        "cards_in": [c.name for c in exp.add],
        "games": n,
        "milestones": rows,
        "deck": _deck_metrics(base_n, res, settings, focus),
    }
