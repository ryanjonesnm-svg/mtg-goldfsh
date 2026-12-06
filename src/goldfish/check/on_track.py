"""Is each milestone on track, the focus turn, and the verdict."""

from __future__ import annotations

from goldfish.config.settings import Settings


def focus_turn(settings: Settings, ms_status: list[dict]) -> tuple[int, str]:
    """The turn the diagnosis looks at: the target of the earliest milestone that
    is off track, else the latest target, else turn 6."""
    off = [m["target_turn"] for m in ms_status if m["target_turn"] and not m["on_track"]]
    if off:
        return min(off), "the target turn of the first milestone that is off track"
    targets = [m.target_turn for m in settings.milestones if m.target_turn]
    if targets:
        return max(targets), "the latest target turn (every milestone is on track)"
    return min(settings.horizon, 6), "turn 6, as no milestone has a target turn"


def milestone_status(res: dict, settings: Settings) -> list[dict]:
    n = len(res["mulligans"])
    bar = settings.on_track_pct
    out = []
    for k, ms in enumerate(settings.milestones):
        turns = res["milestones"][:, k]
        by_turn = [round(100 * float(((turns > 0) & (turns <= t)).mean()), 1) for t in range(1, settings.horizon + 1)]
        at_bar = next((t for t, p in enumerate(by_turn, start=1) if p >= bar), None)
        row = {
            "id": ms.id,
            "label": ms.label,
            "description": ms.describe(),
            "target_turn": ms.target_turn,
            "target_from": ms.target_from,
            "target_text": ms.target_text,
            "by_turn_pct": by_turn,
            "turn_at_bar": at_bar,
            "never_pct": round(100 * float((turns == 0).mean()), 1),
            "games": n,
            "win": ms.win,
            "auto": ms.auto,
            "url": ms.url,
        }
        # A range of target turns ("4-6") is judged at its last turn; the share
        # by its first turn is reported alongside.
        row["by_from_pct"] = by_turn[ms.target_from - 1] if ms.target_from else None
        if ms.target_turn:
            pct = by_turn[ms.target_turn - 1]
            row["by_target_pct"] = pct
            row["on_track"] = pct >= bar
            row["gap_pp"] = round(pct - bar, 1)
        else:
            row["by_target_pct"] = None
            row["on_track"] = None
            row["gap_pp"] = None
        out.append(row)
    return out


def verdict(ms_status: list[dict], bar: float) -> dict:
    targeted = [m for m in ms_status if m["target_turn"]]
    on = [m for m in targeted if m["on_track"]]
    if not targeted:
        return {"status": "no_targets", "headline": "No target turns set: add a target turn to a milestone to get an on-track verdict.", "on_track": 0, "targeted": 0}
    if len(on) == len(targeted):
        head = f"On track: all {len(targeted)} milestones reach their target turn in at least {bar:g}% of games."
        status = "on_track"
    else:
        worst = min((m for m in targeted if not m["on_track"]), key=lambda m: m["gap_pp"])
        when = (f"{bar:g}% of games get there by T{worst['turn_at_bar']}" if worst["turn_at_bar"]
                else f"fewer than {bar:g}% of games get there within the horizon")
        aim = f" (target {worst['target_text']})" if worst.get("target_from") else ""
        head = (f"Off track for {len(targeted) - len(on)} of {len(targeted)} milestones. "
                f"\"{worst['label']}\"{aim} is reached by T{worst['target_turn']} in {worst['by_target_pct']:.1f}% of games "
                f"(needs {bar:g}%); {when}.")
        status = "off_track"
    return {"status": status, "headline": head, "on_track": len(on), "targeted": len(targeted)}
