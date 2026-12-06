"""The player's goal and the bracket the advice aims for."""

from __future__ import annotations

LABELS = {
    "assess": "Where the deck is at",
    "lower": "Lower its power level",
    "consistency": "Make it more consistent",
    "power": "Raise its power level",
}
IMPROVE = ("consistency", "power")  # the goals that work within (or, for power, up to) a bracket
QUESTION = "What do you want to find out?"


def target_bracket(goal: str, aim: int | None, stated: int | None, estimate: int) -> tuple[int, str]:
    """The bracket the advice aims for, and why that one.

    lower: the bracket the player aims for, else the one they picked when the
    deck plays above it, else one below the estimate (bracket 1 stays 1).
    consistency and power: the bracket aimed for, else the one picked, else the
    estimate. (Power may aim above the estimate: the bracket it may go up to.)
    assess: the estimate."""
    if aim is not None and goal != "assess":
        return aim, "the bracket you aimed for"
    if goal == "lower":
        if stated is not None and stated < estimate:
            return stated, "the bracket you picked"
        if estimate == 1:
            return 1, "bracket 1, as the deck already plays like it"
        return estimate - 1, f"one below bracket {estimate}, which the deck plays like"
    if goal in IMPROVE:
        if stated is not None:
            return stated, "the bracket you picked"
        return estimate, f"bracket {estimate}, which the deck plays like, as you were not sure"
    return estimate, "the bracket the deck plays like"
