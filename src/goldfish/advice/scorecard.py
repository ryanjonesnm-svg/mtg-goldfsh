"""Where the deck stands: the bracket it plays like, how fast it wins against
each bracket's turns, and how consistently it does what it is built to do.
Every goal's advice starts from it."""

from __future__ import annotations

import numpy as np

from goldfish.advice.thresholds import NEAR_LIMIT_SHARE
from goldfish.brackets import BRACKET_NAMES, NEVER, first_win_turns
from goldfish.check.run import CheckRun


def scorecard(run: CheckRun) -> dict:
    ck = run.report["check"]
    b = ck["bracket"]
    speed = _speed(run, b)
    consistency = _consistency(run, ck)
    card = {
        "bracket": {"estimate": b["estimate"], "name": b["name"], "stated": b["stated"], "headline": b["headline"],
                    "reasons": [r["text"] for r in b["reasons"]]},
        "speed": speed,
        "consistency": consistency,
    }
    card["lines"] = _lines(card)
    return card


def _speed(run: CheckRun, b: dict) -> dict:
    sp = b["speed"]
    first = first_win_turns(run.base, run.settings.milestones)
    if first is None or not sp["measured"]:
        return {"measured": False}
    horizon = run.settings.horizon
    won = first < NEVER
    capped = np.minimum(first, horizon + 1)
    est = b["estimate"]
    at_estimate = None
    row = next((r for r in sp["rows"] if r["bracket"] == est), None)
    if row is not None:
        limit = sp["too_fast_pct"]
        at_estimate = {"bracket": est, "turn": row["turns"], "pct": row["win_by_pct"], "limit": limit,
                       "too_fast": row["too_fast"], "top_end": row["win_by_pct"] >= NEAR_LIMIT_SHARE * limit}
    return {
        "measured": True,
        "won_pct": round(100 * float(won.mean()), 1),
        "horizon": horizon,
        "median_win_turn": int(np.median(capped)) if won.mean() >= 0.5 else None,
        "fast_quarter_turn": int(np.percentile(capped, 25)) if won.mean() >= 0.25 else None,
        "speed_bracket": sp["bracket"],
        "rows": sp["rows"],
        "too_fast_pct": sp["too_fast_pct"],
        "at_estimate": at_estimate,
        "near_limit_share": NEAR_LIMIT_SHARE,
    }


def _consistency(run: CheckRun, ck: dict) -> dict:
    base, settings = run.base, run.settings
    focus = ck["focus_turn"]
    targeted = [m for m in ck["milestones"] if m["target_turn"] and not m["auto"]]
    costly = 1 if settings.free_mulligan else 0
    stall = base["stall"][:, 1:focus] if focus > 1 else base["stall"][:, :1]
    return {
        "bar": ck["on_track_pct"],
        "targeted": len(targeted),
        "on_track": sum(1 for m in targeted if m["on_track"]),
        "milestones": [{"label": m["label"], "target_text": m["target_text"], "target_turn": m["target_turn"],
                        "by_target_pct": m["by_target_pct"], "on_track": m["on_track"]} for m in targeted],
        "mulligan_pct": round(100 * float((base["mulligans"] > costly).mean()), 1),
        "screw_pct": round(100 * float(base["screwed"].mean()), 1),
        "flood_pct": round(100 * float(base["flooded"].mean()), 1),
        "screw_rule": f"{settings.screw_max_lands} or fewer lands on T{settings.screw_turn}",
        "flood_rule": f"at least {round(100 * settings.flood_fraction)}% of cards seen by T{settings.flood_turn} were lands",
        "colour_screw_pct": round(100 * float((base["cscrew_plan"][:, :focus] > 0).any(axis=1).mean()), 1),
        "stall_pct": round(100 * float((stall > 0).mean()), 1),
        "focus_turn": focus,
    }


def _lines(card: dict) -> list[str]:
    """The scorecard in a few plain sentences."""
    b, sp, c = card["bracket"], card["speed"], card["consistency"]
    out = [f"Plays like at least bracket {b['estimate']} ({b['name']})."]
    if sp["measured"]:
        if sp["median_win_turn"] is not None:
            out.append(f"Half its games are won by T{sp['median_win_turn']}"
                       + (f", and the fastest quarter by T{sp['fast_quarter_turn']}." if sp["fast_quarter_turn"] else "."))
        else:
            out.append(f"It wins within {sp['horizon']} turns in {sp['won_pct']:.1f}% of games, so most games go longer.")
        at = sp["at_estimate"]
        if at is not None:
            where = ("faster than bracket {b} allows" if at["too_fast"] else "at the top end of bracket {b}'s speed" if at["top_end"]
                     else "well within bracket {b}'s speed").format(b=at["bracket"])
            out.append(f"It wins by T{at['turn']} in {at['pct']:.1f}% of games ({at['limit']:g}% or more is too fast for bracket "
                       f"{at['bracket']}): {where}.")
        if sp["speed_bracket"] is not None and sp["speed_bracket"] < b["estimate"]:
            out.append(f"Its speed alone would fit bracket {sp['speed_bracket']} ({BRACKET_NAMES[sp['speed_bracket']]}): the list, "
                       "not the speed, sets the estimate.")
    else:
        out.append("Its speed was not measured: no milestone is marked as how the deck wins.")
    if c["targeted"]:
        out.append(f"{c['on_track']} of {c['targeted']} milestones with a target turn are on track (reached in {c['bar']:g}% of "
                   "games or more).")
    out.append(f"Mulligans that cost a card: {c['mulligan_pct']:.1f}% of games. Screw ({c['screw_rule']}): {c['screw_pct']:.1f}%. "
               f"Flood: {c['flood_pct']:.1f}%. Colour screw on plan spells by T{c['focus_turn']}: {c['colour_screw_pct']:.1f}%.")
    out.append(f"Turns with nothing cast, T2 to T{c['focus_turn']}: {c['stall_pct']:.1f}%.")
    return out

