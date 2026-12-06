"""Findings: graded conclusions with their evidence, one area at a time.

Each area (lands, colours, stalled turns, interaction, tutors, card draw,
fidelity) reads the base run and the experiments that test it, and returns at
most one finding. A verdict is only ever drawn from an experiment; the base
run supplies the evidence."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from goldfish.cards import roles
from goldfish.check.thresholds import COLOUR_SCREW_WATCH_PCT, MEANINGFUL_PP
from goldfish.check.wording import COLOUR_BITS6, COLOUR_NAME, SEVERITY_ORDER
from goldfish.config.settings import Settings
from goldfish.deck.model import Deck
from goldfish.engine.constants import (
    SHORT_SEVERAL,
    STALL_COLOUR,
    STALL_EMPTY,
    STALL_EXPENSIVE,
    STALL_HELD,
    STALL_LABELS,
)
from goldfish.report.static import static_stats

MEANINGFUL = f"an effect counts when it moves an on-track rate by {MEANINGFUL_PP:g}+ points and clears its 95% interval"
NOT_RUN = "not tested: the what-if experiments were not run"
INTERACTION_CAVEAT = " A goldfish cannot value interaction against opponents; this is its cost only."
STALL_ADVICE = {
    STALL_LABELS[STALL_EMPTY]: "Your hand runs out of spells. See the card draw finding.",
    STALL_LABELS[STALL_HELD]: "Your hand is full of cards a goldfish never casts. See the interaction finding.",
    STALL_LABELS[STALL_COLOUR]: "Missing colours stop you casting. See the colour finding.",
    STALL_LABELS[STALL_EXPENSIVE]: "Your spells cost more than you have. See the land finding, and consider cheaper ramp or a lower curve.",
}


@dataclass
class _Context:
    """Everything the findings read: the deck, the base run and the experiments."""

    deck: Deck
    settings: Settings
    res: dict
    ms_status: list[dict]
    experiments: list[dict]
    focus: int
    role_rows: list[dict]
    stats: dict = field(init=False)
    by_id: dict[str, dict] = field(init=False)

    def __post_init__(self):
        self.stats = static_stats(self.deck)
        self.by_id = {e["id"]: e for e in self.experiments}

    @property
    def bar(self) -> float:
        return self.settings.on_track_pct

    def role_row(self, role: str) -> dict | None:
        return next((r for r in self.role_rows if r["role"] == role), None)

    def best(self, exp: dict, sign: int, only_off_track: bool = False):
        return _best_effect(exp, self.ms_status, only_off_track, sign)


@dataclass
class _Stalls:
    shares: dict[str, float]  # stall reason label -> share of turns in the window
    stalled: float  # share of turns with nothing cast
    span: str  # the window, in words


def build_findings(deck: Deck, settings: Settings, res: dict, ms_status: list[dict], exps: list[dict], focus: int,
                   role_rows: list[dict]) -> list[dict]:
    ctx = _Context(deck, settings, res, ms_status, exps, focus, role_rows)
    stalls = _stalls(ctx)
    found = [
        _strategy_finding(ctx),
        _land_finding(ctx),
        _colour_finding(ctx),
        _stall_finding(ctx, stalls),
        _interaction_finding(ctx),
        _tutor_finding(ctx),
        _card_draw_finding(ctx, stalls),
        _fidelity_finding(ctx),
    ]
    return sorted((f for f in found if f is not None), key=lambda f: SEVERITY_ORDER[f["severity"]])


def _finding(area, severity, title, detail, evidence=None, experiments=None, threshold=None) -> dict:
    return {
        "area": area,
        "severity": severity,
        "title": title,
        "detail": detail,
        "evidence": evidence or [],
        "experiments": experiments or [],
        "threshold": threshold,
    }


def _best_effect(exp: dict, ms_status: list[dict], only_off_track: bool, sign: int):
    """The milestone this experiment moves most in the given direction, among
    targeted milestones (optionally only those off track). Returns (row, metric) or None."""
    best = None
    for row, st in zip(exp["milestones"], ms_status):
        m = row.get("on_track")
        if m is None or not m["meaningful"] or (m["diff"] * sign) <= 0:
            continue
        if only_off_track and st["on_track"]:
            continue
        if best is None or abs(m["diff"]) > abs(best[1]["diff"]):
            best = (row, m)
    return best


def _effect_sentence(exp: dict, row: dict, m: dict, bar: float) -> str:
    flip = ""
    if m["a"] < bar <= m["b"]:
        flip = ", which puts it on track"
    elif m["b"] < bar <= m["a"]:
        flip = ", which takes it off track"
    return f"{exp['title']} ({exp['description']}) moves \"{row['label']}\" by T{row['target_turn']} from {m['a']:.1f}% to {m['b']:.1f}% of games{flip}."


def _cast_by(res: dict, cids, turn: int) -> float:
    if not cids:
        return 0.0
    hit = np.zeros(len(res["mulligans"]), dtype=bool)
    for c in cids:
        hit |= (res["cast"][:, c] > 0) & (res["cast"][:, c] <= turn)
    return 100 * float(hit.mean())


def _pct(mask) -> float:
    return 100 * float(np.mean(mask))


# ----- one function per area -----

def _strategy_finding(ctx: _Context) -> dict | None:
    if any(m["target_turn"] for m in ctx.ms_status):
        return None
    return _finding("strategy", "warning", "No target turns set",
                    "Give at least one milestone the turn you want it by. Without targets the check cannot judge lands, "
                    "colours or card types, so the experiments were not run and only the numbers below are shown.")


def _land_evidence(ctx: _Context) -> list[str]:
    res, st, focus, settings = ctx.res, ctx.stats, ctx.focus, ctx.settings
    every_drop = _pct(res["drop"][:, :focus].all(axis=1))
    costly = 1 if settings.free_mulligan else 0
    out = [
        f"{st['lands']} lands" + (f" plus {st['mdfc_lands']} modal double faced lands" if st["mdfc_lands"] else ""),
        f"every land drop made through T{focus} in {every_drop:.1f}% of games; {float(res['lands'][:, focus - 1].mean()):.2f} lands in play on T{focus} on average",
        f"screw {_pct(res['screwed']):.1f}% (2 or fewer lands on T{settings.screw_turn}), flood {_pct(res['flooded']):.1f}%",
        f"mulligans that cost a card: {_pct(res['mulligans'] > costly):.1f}%",
    ]
    if settings.land_range:
        out.append(f"the land count you want: {settings.land_range_text} (modal double faced lands not counted)")
    return out


def _land_step(exp: dict) -> int:
    """+2 for the "lands_+2" experiment, -1 for "lands_-1"."""
    return int(exp["id"].removeprefix("lands_"))


def _land_finding(ctx: _Context) -> dict:
    evidence = _land_evidence(ctx)
    plus = [ctx.by_id[k] for k in ("lands_+1", "lands_+2") if k in ctx.by_id]
    minus = [ctx.by_id[k] for k in ("lands_-1", "lands_-2") if k in ctx.by_id]
    if not (plus or minus):
        return _finding("lands", "info", "Land count", f"Land count {NOT_RUN}.", evidence, [], None)
    have, rng, want = ctx.stats["lands"], ctx.settings.land_range, ctx.settings.land_range_text

    def in_range(e: dict) -> bool:
        """The player's land range, when set, rules out advice that leaves it unless a milestone is off track."""
        return rng is None or rng[0] <= have + _land_step(e) <= rng[1]

    plus_off = [(e, b) for e in plus if (b := ctx.best(e, +1, only_off_track=True))]
    plus_every = [(e, b) for e in plus if (b := ctx.best(e, +1))]
    plus_any = [p for p in plus_every if in_range(p[0])]
    minus_hurts = [(e, b) for e in minus if (b := ctx.best(e, -1))]
    minus_every = [(e, b) for e in minus if (b := ctx.best(e, +1))]
    minus_helps = [p for p in minus_every if in_range(p[0])]
    ids = [e["id"] for e in plus + minus]
    evidence += [f"outside the {want} lands you want, so not suggested: {_effect_sentence(e, row, m, ctx.bar)}"
                 for e, (row, m) in plus_every + minus_every if not in_range(e)]

    def biggest(pairs):
        e, (row, m) = max(pairs, key=lambda x: x[1][1]["diff"])
        return _effect_sentence(e, row, m, ctx.bar), row, e

    if plus_off:
        inside = [p for p in plus_off if in_range(p[0])]
        sentence, row, e = biggest(inside or plus_off)
        title = f"Too few lands for \"{row['label']}\" by T{row['target_turn']}"
        if not inside:
            title = f"\"{row['label']}\" by T{row['target_turn']} is off track, and more lands help only past the {want} you want"
            sentence += (f" That makes {have + _land_step(e)} lands: to stay inside your range, this milestone "
                         "needs more ramp or cheaper cards, or a later target.")
        return _finding("lands", "problem", title, sentence, evidence, ids, MEANINGFUL)
    if rng and not rng[0] <= have <= rng[1]:
        detail = f"The list has {have} lands, {'fewer' if have < rng[0] else 'more'} than the {want} you want."
        if have < rng[0] and plus_every:
            detail += " " + biggest(plus_every)[0]
        elif have > rng[1] and minus_hurts:
            e, (row, m) = min(minus_hurts, key=lambda x: x[1][1]["diff"])
            detail += " Cutting lands has a cost here: " + _effect_sentence(e, row, m, ctx.bar)
        return _finding("lands", "warning", f"Land count is outside the {want} you want", detail, evidence, ids, MEANINGFUL)
    if minus_helps and not minus_hurts:
        sentence, _row, _e = biggest(minus_helps)
        return _finding("lands", "warning", "You could run fewer lands",
                        sentence + " Cutting lands did not slow any milestone.", evidence, ids, MEANINGFUL)
    if minus and not minus_hurts and not plus_any:
        detail = (f"Neither cutting nor adding up to two lands changed any on-track rate by {MEANINGFUL_PP:g} points or more"
                  + (f", within the {want} lands you want." if rng else "."))
        if rng is None or have - 1 >= rng[0]:
            detail += " If you flood late, you could try a land fewer."
        return _finding("lands", "info", "Lands are not what limits this deck", detail, evidence, ids, MEANINGFUL)
    if plus_any:
        sentence, _row, _e = biggest(plus_any)
        return _finding("lands", "info", "More lands would make an on-track milestone more reliable",
                        sentence + " Everything is already on track, so this is a trade-off, not a fix.", evidence, ids, MEANINGFUL)
    inside = f" {have} lands is inside the {want} you want." if rng else ""
    detail = ("Cutting lands slows your milestones and adding them does not speed them up meaningfully: the land count looks right "
              "for your targets." + inside)
    if minus_hurts:
        e, (row, m) = min(minus_hurts, key=lambda x: x[1][1]["diff"])
        detail = (_effect_sentence(e, row, m, ctx.bar) + " Adding lands does not help meaningfully"
                  + (" within the range you want" if rng and plus_every else "") + ", so the count looks right for your targets." + inside)
    elif rng and (plus_every or minus_every):
        detail = f"No land count inside the {want} you want does meaningfully better than your {have}."
    return _finding("lands", "ok", "Land count looks right", detail, evidence, ids, MEANINGFUL)


def _colour_finding(ctx: _Context) -> dict:
    res, focus = ctx.res, ctx.focus
    plan = res["cscrew_plan"][:, :focus]
    anyc = res["cscrew"][:, :focus]
    plan_pct = _pct((plan > 0).any(axis=1))
    any_pct = _pct((anyc > 0).any(axis=1))
    screw = plan if plan_pct > COLOUR_SCREW_WATCH_PCT else anyc
    miss = {bit: _pct(((screw & bit) > 0).any(axis=1)) for bit in COLOUR_BITS6}
    several = _pct(((screw & SHORT_SEVERAL) > 0).any(axis=1))
    ev = [
        f"colour screw on spells you would cast for your plan, by T{focus}: {plan_pct:.1f}% of games",
        f"counting held interaction too: {any_pct:.1f}% of games (a spell you could afford, but not in the right colours)",
    ]
    ev += [f"one more {COLOUR_NAME[b]} source would have fixed it: {p:.1f}% of games"
           for b, p in sorted(miss.items(), key=lambda kv: -kv[1]) if p >= 0.5]
    if several >= 0.5:
        ev.append(f"short by two or more sources: {several:.1f}% of games")
    ev.append("sources: " + ", ".join(f"{k} {v}" for k, v in ctx.stats["sources"].items() if v))
    watch = f"checked when colour screw exceeds {COLOUR_SCREW_WATCH_PCT:g}% of games; {MEANINGFUL}"

    exp = ctx.by_id.get("colour_swap")
    if exp is not None:
        return _colour_swap_finding(ctx, exp, ev, watch)
    if max(plan_pct, any_pct) > COLOUR_SCREW_WATCH_PCT and not ctx.experiments:
        return _finding("colours", "info", "Frequent colour screw", f"A basic land swap was {NOT_RUN}.", ev, [], watch)
    if max(plan_pct, any_pct) > COLOUR_SCREW_WATCH_PCT:
        return _finding("colours", "warning", "Colour screw, with no simple basic swap to test",
                        "Colour screw is frequent, but the deck has no basics of a less needed colour to trade.", ev, [], watch)
    return _finding("colours", "ok", "Colours are fine", f"Colour screw by T{focus} in only {any_pct:.1f}% of games.", ev, [], watch)


def _colour_swap_finding(ctx: _Context, exp: dict, ev: list[str], watch: str) -> dict:
    best_off = ctx.best(exp, +1, only_off_track=True)
    best_any = ctx.best(exp, +1)
    hurt = ctx.best(exp, -1)
    held_fix = next((m for m in exp["deck"] if m["key"] == "colour_any" and m["meaningful"] and m["diff"] < 0), None)
    ids = [exp["id"]]
    if best_off:
        return _finding("colours", "problem", "Colour sources are holding you back", _effect_sentence(exp, *best_off, ctx.bar), ev, ids, watch)
    if best_any and not hurt:
        return _finding("colours", "warning", "Your mana base is slightly off colour", _effect_sentence(exp, *best_any, ctx.bar), ev, ids, watch)
    if held_fix and not hurt:
        return _finding("colours", "warning", "Your interaction is often the wrong colour",
                        f"{exp['title']} cuts colour screw (including held interaction) from {held_fix['a']:.1f}% to {held_fix['b']:.1f}% "
                        "of games without slowing any milestone. A goldfish never casts interaction, so this matters in real games only.",
                        ev, ids, watch)
    return _finding("colours", "info", "Some colour screw, but rebalancing basics does not help",
                    f"{exp['title']} did not improve any milestone meaningfully" + (" and slowed one." if hurt else ".") +
                    " The colour screw comes from specific costs, so look at the cards stuck in hand rather than the basics.",
                    ev, ids, watch)


def _stalls(ctx: _Context) -> _Stalls:
    lo = 1 if ctx.focus > 1 else 0
    window = ctx.res["stall"][:, lo:ctx.focus]
    shares = {label: _pct(window == code) for code, label in STALL_LABELS.items()}
    span = f"T{lo + 1} to T{ctx.focus}" if ctx.focus > lo + 1 else f"T{ctx.focus}"
    return _Stalls(shares, _pct(window > 0), span)


def _stall_finding(ctx: _Context, stalls: _Stalls) -> dict:
    ev = [f"nothing cast on {stalls.stalled:.1f}% of turns {stalls.span}"]
    ev += [f"{label}: {p:.1f}% of turns" for label, p in sorted(stalls.shares.items(), key=lambda kv: -kv[1]) if p >= 0.5]
    top_label, top_share = max(stalls.shares.items(), key=lambda kv: kv[1])
    detail = f"On {stalls.stalled:.1f}% of turns {stalls.span} you cast nothing."
    if top_share >= 1:
        detail += f" The most common reason: {top_label} ({top_share:.1f}% of turns). {STALL_ADVICE[top_label]}"
    return _finding("bricks", "info", "Turns where nothing was cast", detail, ev, [], "descriptive; the experiments carry the verdicts")


def _interaction_finding(ctx: _Context) -> dict | None:
    rem = ctx.role_row(roles.REMOVAL)
    if not rem:
        return None
    exp = ctx.by_id.get("removal_for_rocks")
    ev = [
        f"{rem['count']} removal and interaction cards (held: never cast in a goldfish)",
        f"on T{ctx.focus}, {rem['avg_in_hand']:.2f} of them in hand on average; 2 or more in {rem['two_plus_in_hand_pct']:.1f}% of games",
    ]
    if exp is None:
        return _finding("interaction", "info", "Interaction", f"Its cost in speed was {NOT_RUN}." + INTERACTION_CAVEAT, ev, [], MEANINGFUL)
    severity, title = "info", "Interaction costs little speed"
    detail = "Swapping some interaction for mana rocks does not move any milestone meaningfully."
    best_off = ctx.best(exp, +1, only_off_track=True)
    best_any = ctx.best(exp, +1)
    per_card = len(exp["cards_in"]) or 1
    if best_off:
        severity, title = "warning", "Interaction is slowing your plan"
        detail = _effect_sentence(exp, *best_off, ctx.bar) + f" That is about {best_off[1]['diff'] / per_card:.1f} points per card."
    elif best_any:
        title = "Interaction has a measurable cost"
        detail = _effect_sentence(exp, *best_any, ctx.bar) + " Everything stays on track, so this is the price of the interaction you chose."
    return _finding("interaction", severity, title, detail + INTERACTION_CAVEAT, ev, [exp["id"]], MEANINGFUL)


def _tutor_finding(ctx: _Context) -> dict | None:
    tut = ctx.role_row(roles.TUTOR)
    if not tut:
        return None
    exp = ctx.by_id.get("tutor_for_rocks")
    tutor_cids = [cid for cid, c in enumerate(ctx.deck.cards) if c.role == roles.TUTOR]
    ev = [f"{tut['count']} tutors; at least one cast by T{ctx.focus} in {_cast_by(ctx.res, tutor_cids, ctx.focus):.1f}% of games"]
    if exp is None:
        return _finding("tutors", "info", "Tutors", f"Their effect on speed was {NOT_RUN}.", ev, [], MEANINGFUL)
    severity, title = "info", "Tutors are neutral for these milestones"
    detail = "Swapping tutors for mana rocks does not move any milestone meaningfully."
    faster = ctx.best(exp, +1)
    slower = ctx.best(exp, -1)
    if slower and not faster:
        severity, title = "ok", "Tutors are pulling their weight"
        detail = _effect_sentence(exp, *slower, ctx.bar) + " They find your milestone cards faster than ramp would."
    elif faster and not slower:
        severity = "warning" if ctx.best(exp, +1, only_off_track=True) else "info"
        title = "Tutors are slower than ramp here"
        detail = _effect_sentence(exp, *faster, ctx.bar) + " Tutors spend a turn's mana finding a card; for these milestones mana is worth more."
    elif faster and slower:
        title = "Tutors trade one milestone for another"
        row, m = slower
        detail = (_effect_sentence(exp, *faster, ctx.bar)[:-1] +
                  f", but drops \"{row['label']}\" by T{row['target_turn']} from {m['a']:.1f}% to {m['b']:.1f}%. "
                  "Keep the tutors if that milestone matters more.")
    return _finding("tutors", severity, title, detail, ev, [exp["id"]], MEANINGFUL)


def _card_draw_finding(ctx: _Context, stalls: _Stalls) -> dict | None:
    exp = ctx.by_id.get("more_draw")
    if exp is None:
        return None
    draw = ctx.role_row(roles.CARD_DRAW)
    ev = [f"turns with no spells in hand: {stalls.shares[STALL_LABELS[STALL_EMPTY]]:.1f}% of turns {stalls.span}",
          f"{draw['count'] if draw else 0} card draw cards"]
    best = ctx.best(exp, +1)
    if best:
        severity = "warning" if ctx.best(exp, +1, only_off_track=True) else "info"
        return _finding("cards", severity, "You run out of cards", _effect_sentence(exp, *best, ctx.bar), ev, [exp["id"]], MEANINGFUL)
    return _finding("cards", "info", "Empty hands happen, but more draw does not speed up these milestones",
                    f"{exp['title']} did not improve any milestone meaningfully.", ev, [exp["id"]], MEANINGFUL)


def _fidelity_finding(ctx: _Context) -> dict | None:
    tier1 = [c for c in ctx.deck.cards if c.tier == 1 and not c.is_land and c.role != roles.UNMATCHED]
    unmatched = [c for c in ctx.deck.cards if c.role == roles.UNMATCHED]
    # combo milestones measure only whether the pieces are ready, so their text does not matter there
    plan_names = {nm for ms in ctx.settings.milestones if not ms.auto for nm in ms.cards}
    plan_tier1 = [c.name for c in tier1 if c.name in plan_names]
    if unmatched or plan_tier1:
        ev = []
        if unmatched:
            ev.append(f"{len(unmatched)} unmatched card names: " + ", ".join(c.name for c in unmatched[:8]))
        if plan_tier1:
            ev.append("milestone cards treated as plain N-drops: " + ", ".join(plan_tier1))
        parts = []
        if unmatched:
            parts.append(f"{len(unmatched)} card name{'s' if len(unmatched) > 1 else ''} did not match any card in Scryfall's data, so "
                         f"{'they sit' if len(unmatched) > 1 else 'it sits'} in the library and {'are' if len(unmatched) > 1 else 'is'} never cast.")
        if plan_tier1:
            parts.append(f"{'All other cards were recognised, but ' if unmatched else 'Every card was recognised, but '}"
                         f"{len(plan_tier1)} of your milestone cards {'have' if len(plan_tier1) > 1 else 'has'} rules text the simulator "
                         "does not model yet (Tier 1): they are cast for their mana cost and their text is ignored.")
        title = "Some cards are not recognised" if unmatched else "Some milestone cards' text is not modelled"
        return _finding("fidelity", "warning", title, " ".join(parts) + " Results that depend on them are approximate.", ev, [], None)
    if tier1:
        return _finding("fidelity", "info", f"{len(tier1)} cards are modelled as plain N-drops",
                        "Their rules text is ignored (Tier 1). None of them is a milestone card.", [", ".join(c.name for c in tier1[:12])], [], None)
    return None
