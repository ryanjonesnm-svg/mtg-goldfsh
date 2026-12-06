"""Running the whole deck check."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Callable

import numpy as np

from goldfish import brackets, engine
from goldfish.check.diagnostics import role_table, stuck_cards, turn_breakdown
from goldfish.check.experiments import design_experiments, measure
from goldfish.check.findings import build_findings
from goldfish.check.on_track import focus_turn, milestone_status, verdict
from goldfish.check.thresholds import (
    COLOUR_SCREW_WATCH_PCT,
    EMPTY_HAND_WATCH_PCT,
    MAX_EXPERIMENT_GAMES,
    MEANINGFUL_PP,
)
from goldfish.check.variants import make_variant
from goldfish.check.wording import CAVEATS, coverage_caveat
from goldfish.combos import MAX_COMBO_MILESTONES, combo_milestones
from goldfish.config.milestones import Milestone
from goldfish.config.settings import Settings
from goldfish.data.scryfall import CardIndex
from goldfish.data.spellbook import Combo, ComboIndex
from goldfish.deck.model import Deck
from goldfish.report.build import build_report

Progress = Callable[[str, int, int], None]
NOT_CHECKED = "Two-card combos were not checked: Commander Spellbook data was not available."


@dataclass
class CheckRun:
    """A finished check and what it was built from, for the advice that follows
    (goldfish.advice): the report, the base run's per game results, the
    settings it ran with (combo milestones added) and the two-card combos found."""

    report: dict
    base: dict
    settings: Settings
    combos: list[Combo]


def run_check(
    deck: Deck,
    settings: Settings,
    index: CardIndex,
    workers: int | None = None,
    progress: Progress | None = None,
    experiments: bool = True,
    combos: ComboIndex | None = None,
    combos_note: str | None = None,
) -> dict:
    """Simulate the deck, estimate its bracket, judge it against its target
    turns, and run the what-if experiments. Returns the standard report with a
    "check" section added. settings must be complete (milestones, seed) and
    validated; the caller's settings are not changed."""
    return run_check_parts(deck, settings, index, workers, progress, experiments, combos, combos_note).report


def run_check_parts(
    deck: Deck,
    settings: Settings,
    index: CardIndex,
    workers: int | None = None,
    progress: Progress | None = None,
    experiments: bool = True,
    combos: ComboIndex | None = None,
    combos_note: str | None = None,
) -> CheckRun:
    """run_check, keeping what the advice needs alongside the report.

    Two-card combos found in `combos` (Commander Spellbook data) that win or
    are infinite are added as milestones, so the simulation measures how early
    each can go off. With no combo data the check says combos were not checked."""
    say = progress or (lambda phase, done, total: None)
    settings = dataclasses.replace(settings, milestones=list(settings.milestones))
    found = combos.find(deck) if combos is not None else []
    if combos is None and combos_note is None:
        combos_note = NOT_CHECKED
    content_part = brackets.content(deck, found)
    auto, left_out = combo_milestones(found, {m.id for m in settings.milestones}, settings.opponents)
    settings.milestones.extend(auto)
    if left_out:
        extra = f"{len(left_out)} more two-card combos were found but not simulated (at most {MAX_COMBO_MILESTONES} are)."
        combos_note = f"{combos_note} {extra}" if combos_note else extra
    settings.validate()

    prep = engine.prepare(deck, settings)
    policy = engine.MulliganPolicy(settings, engine.load_custom_keep(settings.mulligan_custom))
    iters = settings.iterations
    base = engine.run([prep], settings, settings.seed, iters, workers, lambda d, t: say("Simulating your deck", d, t))[0]
    bracket = brackets.estimate(content_part, brackets.speed(base, settings.milestones), settings.bracket, combos_note,
                                brackets.early_infinite(base, settings.milestones))
    commander_names = [deck.cards[c].name for c in deck.commanders]
    bracket["notes"][:0] = brackets.commander_alone_notes(settings.milestones, commander_names)
    _add_simulated_combos(bracket["combos"], auto, settings.milestones, base)
    bracket["combos_checked"] = combos is not None
    if settings.bracket is None:
        settings.bracket_estimate = bracket["estimate"]
    report = build_report(deck, settings, policy, base, settings.seed, iters)
    ms_status = milestone_status(base, settings)
    focus, focus_why = focus_turn(settings, ms_status)
    exp_rows, skipped, n_exp = _experiments(deck, settings, index, base, focus, experiments, workers, say)

    roles = role_table(deck, base, focus)
    report["check"] = {
        "on_track_pct": settings.on_track_pct,
        "bracket": bracket,
        "on_track_basis": settings.on_track_basis,
        "focus_turn": focus,
        "focus_reason": focus_why,
        "verdict": verdict(ms_status, settings.on_track_pct),
        "milestones": ms_status,
        "findings": build_findings(deck, settings, base, ms_status, exp_rows, focus, roles),
        "turns": turn_breakdown(base, settings),
        "stuck_cards": stuck_cards(deck, base, focus),
        "roles": roles,
        "experiments": exp_rows,
        "experiment_games": n_exp if exp_rows else 0,
        "skipped_experiments": skipped,
        "caveats": [c for c in [coverage_caveat(report["static"]["text_read"])] if c] + CAVEATS,
        "heuristics": {
            "meaningful_pp": MEANINGFUL_PP,
            "colour_screw_watch_pct": COLOUR_SCREW_WATCH_PCT,
            "empty_hand_watch_pct": EMPTY_HAND_WATCH_PCT,
        },
    }
    say("Check done", 1, 1)
    return CheckRun(report, base, settings, found)


def _add_simulated_combos(rows: list[dict], auto: list[Milestone], milestones: list[Milestone], base: dict) -> None:
    """Mark each combo row simulated or not; a simulated one gets how often it
    was ready, and what of its prerequisites was checked, assumed or not simulated."""
    column = {m.id: k for k, m in enumerate(milestones)}
    simulated = {m.id: m for m in auto}
    horizon = base["mana"].shape[1]
    for row in rows:
        m = simulated.get(f"combo_{row['id']}")
        row["simulated"] = m is not None
        row["held_in_hand"] = list(m.hand_pieces) if m else []
        if m is None:
            continue
        turns = base["milestones"][:, column[m.id]]
        reached = turns[turns > 0]
        row["counts_as_win"] = m.win
        row["ready_pct"] = round(100 * float((turns > 0).mean()), 1)
        row["ready_by_turn_6_pct"] = round(100 * float(((turns > 0) & (turns <= brackets.MIN_TURNS[3])).mean()), 1)
        row["median_ready_turn"] = int(np.median(reached)) if len(reached) * 2 >= len(turns) else None
        row["horizon_turns"] = horizon
        row["checked"] = m.combo.checked if m.combo else []
        row["assumed"] = list(m.combo.assumed) if m.combo else []
        row["unmodelled"] = list(m.combo.unmodelled) if m.combo else []


def _experiments(deck: Deck, settings: Settings, index: CardIndex, base: dict, focus: int, wanted: bool,
                 workers: int | None, say: Progress) -> tuple[list[dict], list[str], int]:
    """The what-if experiments: rows, the reasons any were not run, and games per experiment."""
    n_exp = min(settings.iterations, MAX_EXPERIMENT_GAMES)
    if wanted and not any(m.target_turn for m in settings.milestones):
        return [], ["all: no milestone has a target turn, so there is nothing to judge the experiments against"], n_exp
    if not wanted:
        return [], ["all: experiments switched off"], n_exp
    exps, skipped = design_experiments(deck, settings, index, base, focus)
    rows: list[dict] = []
    if exps:
        variants = [make_variant(deck, np.asarray(deck.library), e.out, e.add, f"{deck.name} ({e.title})") for e in exps]
        preps = [engine.prepare(v, settings, s, missing_ok=True) for v, s in variants]
        results = engine.run(preps, settings, settings.seed, n_exp, workers, lambda d, t: say("Running what-if experiments", d, t))
        for e, (v, _), r in zip(exps, variants, results):
            rows.append(measure(e, base, r, settings, n_exp, focus, v.cards))
    return rows, skipped, n_exp
