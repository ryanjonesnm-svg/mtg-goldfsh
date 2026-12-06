"""What a swap changed: how soon the deck wins, how early its infinite combos
are ready, and each of the player's milestones, measured game by game against
the same shuffles of the unchanged deck, with 95% intervals.

Each measure carries "effect": +1 when the changed deck is faster or more
reliable, -1 when it is slower or less reliable, 0 when the difference is
inside its 95% interval or smaller than MIN_EFFECT_PP points (MIN_EFFECT_TURNS
for turns)."""

from __future__ import annotations

import numpy as np

from goldfish.advice.thresholds import MIN_EFFECT_PP, MIN_EFFECT_TURNS
from goldfish.brackets import early_combo_turns, first_win_turns
from goldfish.brackets.speed import EARLY_TURN
from goldfish.check.experiments import reached_by
from goldfish.check.thresholds import MEANINGFUL_PP
from goldfish.compare.paired import paired_metric
from goldfish.config.settings import Settings


def head(res: dict, n: int) -> dict:
    """The first n games of a run (the games a shorter variant run pairs with)."""
    return {k: v[:n] for k, v in res.items()}


def _flag(m: dict, turns: bool = False) -> dict:
    faster = m["diff"] < 0 if turns else m["diff"] > 0
    counts = m["significant"] and abs(m["diff"]) >= (MIN_EFFECT_TURNS if turns else MIN_EFFECT_PP)
    m["effect"] = 0 if not counts else (1 if faster else -1)
    m["meaningful"] = bool(m["significant"] and (turns or abs(m["diff"]) >= MEANINGFUL_PP))
    return m


def win_turn_metric(fa: np.ndarray, fb: np.ndarray, horizon: int) -> dict:
    return _flag(paired_metric(f"average winning turn (no win counts as T{horizon + 1})", np.minimum(fa, horizon + 1),
                               np.minimum(fb, horizon + 1), True, "turns", 1, 2), turns=True)


def measure(base: dict, res: dict, settings: Settings, n: int, limit_turn: int | None) -> dict:
    """A variant's results against the base run's first n games. limit_turn is
    the turn a bracket's speed is judged at (wins by then), or None."""
    b = head(base, n)
    ms = settings.milestones
    horizon = settings.horizon
    out: dict = {}
    fa, fb = first_win_turns(b, ms), first_win_turns(res, ms)
    if fa is not None:
        out["win_turn"] = win_turn_metric(fa, fb, horizon)
        if limit_turn:
            out["win_by"] = _flag(paired_metric(f"wins by T{limit_turn}", fa <= limit_turn, fb <= limit_turn, True, "%", 100, 1))
    ea, eb = early_combo_turns(b, ms), early_combo_turns(res, ms)
    if ea is not None:
        out["early_combo"] = _flag(paired_metric(f"an infinite combo ready by T{EARLY_TURN}", ea <= EARLY_TURN, eb <= EARLY_TURN,
                                                 True, "%", 100, 1))
    rows = []
    for k, m in enumerate(ms):
        if m.auto:
            continue  # combo milestones count through early_combo and the win turn
        ta, tb = b["milestones"][:, k].astype(int), res["milestones"][:, k].astype(int)
        if m.target_turn:
            row = _flag(paired_metric(f"{m.label} by T{m.target_turn}", reached_by(ta, m.target_turn), reached_by(tb, m.target_turn),
                                      True, "%", 100, 1))
        else:
            row = _flag(paired_metric(f"{m.label}, average turn (never counts as T{horizon + 1})", np.where(ta > 0, ta, horizon + 1),
                                      np.where(tb > 0, tb, horizon + 1), True, "turns", 1, 2), turns=True)
        row["id"] = m.id
        row["targeted"] = bool(m.target_turn)
        rows.append(row)
    out["milestones"] = rows
    return out


def all_metrics(measures: dict) -> list[dict]:
    return [m for k in ("win_turn", "win_by", "early_combo") if (m := measures.get(k))] + measures.get("milestones", [])


def change_text(m: dict) -> str:
    """"wins by T8: 41.2% to 30.5% of games (-10.7 points, +/- 1.9)"."""
    if m["unit"] == "%":
        return f"{m['metric']}: {m['a']:.1f}% to {m['b']:.1f}% of games ({m['diff']:+.1f} points, +/- {m['ci95']:.1f})"
    return f"{m['metric']}: {m['a']:.2f} to {m['b']:.2f} ({m['diff']:+.2f} turns, +/- {m['ci95']:.2f})"
