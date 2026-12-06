"""How early the deck wins, and how early its infinite combos are ready,
against each bracket's turns."""

from __future__ import annotations

import numpy as np

from goldfish.brackets.criteria import MIN_TURNS, TOO_FAST_PCT
from goldfish.config.milestones import Milestone

NEVER = 10_000  # a turn later than any horizon, for "not reached"
EARLY_TURN = MIN_TURNS[3]  # bracket 3 rules out early-game two-card infinite combos


def _first_turns(res: dict, ks: list[int]) -> np.ndarray:
    turns = res["milestones"][:, ks].astype(np.int32)
    turns[turns == 0] = NEVER
    return turns.min(axis=1)


def commander_alone_notes(milestones: list[Milestone], commander_names: list[str]) -> list[str]:
    """A milestone marked as how the deck wins that the commander alone
    reaches (cast, or on the battlefield): almost always a slip, as the speed
    then counts every game the commander comes down as a win."""
    cmd = {n.lower() for n in commander_names}
    out = []
    for m in milestones:
        if not m.win or m.auto:
            continue
        names = {c.lower() for c in m.cards}
        mine = names & cmd
        if m.type in ("cast", "any_on_battlefield"):
            alone = bool(mine)
        elif m.type == "some_on_battlefield":
            alone = len(mine) >= m.count
        elif m.type == "all_on_battlefield":
            alone = bool(names) and names <= cmd
        else:
            alone = False
        if alone:
            how = "cast" if m.type == "cast" else "on the battlefield"
            out.append(f"\"{m.label}\" is marked as how the deck wins, but your commander alone being {how} reaches it, so "
                       "every game where the commander comes down counts as a win in the speed above. If the deck wins "
                       "another way (combat, say), make it a step in the strategy instead.")
    return out


def _win_turns(res: dict, milestones: list[Milestone]) -> tuple[np.ndarray, np.ndarray] | None:
    """Per game, the first turn a milestone marked as a win was reached and the
    kill clock's turn, NEVER where not; None when neither is measured."""
    ks = [k for k, m in enumerate(milestones) if m.win]
    kill = res.get("kill")
    if not ks and kill is None:
        return None
    n = len(res["milestones"])
    by_milestone = _first_turns(res, ks) if ks else np.full(n, NEVER, dtype=np.int32)
    by_kill = np.full(n, NEVER, dtype=np.int32)
    if kill is not None:
        by_kill[kill > 0] = kill[kill > 0]
    return by_milestone, by_kill


def first_win_turns(res: dict, milestones: list[Milestone]) -> np.ndarray | None:
    """Per game, the first turn the deck wins by a marked win or the kill
    clock (NEVER when it does not), or None when no win is measured."""
    turns = _win_turns(res, milestones)
    return None if turns is None else np.minimum(*turns)


def speed(res: dict, milestones: list[Milestone]) -> dict:
    """The first turn each game wins, by whichever comes first: a milestone
    marked as a win (the player's, or a combo that wins) or the kill clock
    (every opponent dead from damage, poison or an alternate win), and the
    share of games that win within each bracket's turns."""
    turns = _win_turns(res, milestones)
    if turns is None:
        return {"measured": False, "win_milestones": [], "kill_clock": False, "rows": [], "bracket": None,
                "too_fast_pct": TOO_FAST_PCT, "won_pct": 0.0, "first_by_kill_pct": 0.0}
    by_milestone, by_kill = turns
    ks = [k for k, m in enumerate(milestones) if m.win]
    first = np.minimum(by_milestone, by_kill)
    won = first < NEVER
    rows = []
    bracket = 5
    for b in (1, 2, 3, 4):
        turns = MIN_TURNS[b]
        pct = round(100 * float((first <= turns).mean()), 1)
        too_fast = pct >= TOO_FAST_PCT
        rows.append({"bracket": b, "turns": turns, "win_by_pct": pct, "too_fast": too_fast})
        if not too_fast and bracket == 5:
            bracket = b
    first_by_kill = won & (by_kill <= by_milestone)
    return {
        "measured": True,
        "win_milestones": [milestones[k].label for k in ks],
        "kill_clock": res.get("kill") is not None,
        "rows": rows,
        "bracket": bracket,
        "too_fast_pct": TOO_FAST_PCT,
        "won_pct": round(100 * float(won.mean()), 1),
        "first_by_kill_pct": round(100 * float(first_by_kill.sum() / max(1, won.sum())), 1),
    }


def early_combo_turns(res: dict, milestones: list[Milestone]) -> np.ndarray | None:
    """Per game, the first turn a two-card infinite combo was ready (NEVER
    when none was), or None when the deck has no infinite combo milestone."""
    ks = [k for k, m in enumerate(milestones) if m.infinite]
    return _first_turns(res, ks) if ks else None


def early_infinite(res: dict, milestones: list[Milestone]) -> dict:
    """How often a two-card infinite combo is ready by turn EARLY_TURN.
    TOO_FAST_PCT of games or more is early-game, which bracket 3 rules out."""
    ks = [k for k, m in enumerate(milestones) if m.infinite]
    if not ks:
        return {"measured": False, "turn": EARLY_TURN, "pct": 0.0, "too_early": False, "combos": [], "too_fast_pct": TOO_FAST_PCT}
    pct = round(100 * float((_first_turns(res, ks) <= EARLY_TURN).mean()), 1)
    per_combo = []
    for k in ks:
        col = res["milestones"][:, k]
        per_combo.append({"label": milestones[k].label, "pct": round(100 * float(((col > 0) & (col <= EARLY_TURN)).mean()), 1)})
    per_combo.sort(key=lambda r: -r["pct"])
    return {"measured": True, "turn": EARLY_TURN, "pct": pct, "too_early": pct >= TOO_FAST_PCT, "combos": per_combo,
            "too_fast_pct": TOO_FAST_PCT}
