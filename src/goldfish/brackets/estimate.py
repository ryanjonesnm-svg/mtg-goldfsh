"""The bracket estimate: the list, its speed and its early combos together."""

from __future__ import annotations

from goldfish.brackets.content import make_reason
from goldfish.brackets.criteria import BRACKET_NAMES, CAVEATS, MIN_TURNS, TOO_FAST_PCT


def estimate(content_part: dict, speed_part: dict, stated: int | None, combos_note: str | None,
             early_part: dict | None = None) -> dict:
    reasons = list(content_part["reasons"])
    sp = speed_part
    if sp["measured"] and sp["bracket"] > 1:
        reasons.append(_speed_reason(sp))
    if early_part and early_part["too_early"]:
        reasons.append(_early_combo_reason(early_part))
    reasons.sort(key=lambda r: -r["bracket"])
    est = max([r["bracket"] for r in reasons], default=1)
    headline, relation = _headline(est, stated)
    notes = []
    if not sp["measured"]:
        notes.append("Speed not measured: no milestone is marked as how the deck wins, and no two-card combo that wins was "
                     "found. Mark your win condition on the strategy step to include speed.")
    if combos_note:
        notes.append(combos_note)
    return {
        "stated": stated,
        "estimate": est,
        "name": BRACKET_NAMES[est],
        "relation": relation,
        "headline": headline,
        "reasons": reasons,
        "game_changers": content_part["game_changers"],
        "mass_land_denial": content_part["mass_land_denial"],
        "extra_turns": content_part["extra_turns"],
        "combos": content_part["combos"],
        "speed": sp,
        "early_combos": early_part or {"measured": False},
        "notes": notes,
        "caveats": CAVEATS,
        "names": BRACKET_NAMES,
        "min_turns": MIN_TURNS,
    }


def _speed_reason(sp: dict) -> dict:
    row = next(r for r in sp["rows"] if r["bracket"] == sp["bracket"] - 1)
    ways = list(sp["win_milestones"][:4]) + (["and more"] if len(sp["win_milestones"]) > 4 else [])
    if sp.get("kill_clock"):
        ways.append("the kill clock (every opponent dead)")
    return make_reason(sp["bracket"], "speed",
                       f"Wins by turn {row['turns']} in {row['win_by_pct']:g}% of games; {TOO_FAST_PCT:g}% or more is too "
                       f"fast for bracket {row['bracket']} (at least {row['turns']} turns before anyone wins).",
                       [", ".join(ways)])


def _early_combo_reason(early: dict) -> dict:
    shown = [f"{c['label'].removeprefix('Combo: ')} ({c['pct']:g}%)" for c in early["combos"] if c["pct"] > 0]
    return make_reason(4, "early_combos",
                       f"A two-card infinite combo is ready by turn {early['turn']} in {early['pct']:g}% of games: early-game "
                       f"two-card infinite combos are out of bracket 3 ({TOO_FAST_PCT:g}% or more of games counts as early here).",
                       shown)


def _headline(est: int, stated: int | None) -> tuple[str, str]:
    name = BRACKET_NAMES[est]
    if stated is None:
        return (f"You were not sure of the bracket. The deck plays like at least bracket {est} ({name}), so the check uses "
                f"bracket {est}'s bar.", "unsure")
    if est > stated:
        return f"You picked bracket {stated}, but the deck plays like at least bracket {est} ({name}).", "higher"
    if est < stated:
        return (f"You picked bracket {stated}. Nothing the tool can see pushes the deck above bracket {est}; "
                "intent, theme and power decide the rest.", "lower")
    return f"Bracket {stated} fits: nothing the tool can see pushes the deck higher.", "same"
