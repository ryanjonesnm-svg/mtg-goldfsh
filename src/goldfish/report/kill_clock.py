"""The kill clock part of the report: how soon every opponent is out, how,
and how much life they have lost by each turn."""

from __future__ import annotations

from goldfish.config.settings import STARTING_LIFE, Settings
from goldfish.engine.constants import KILL_LABELS
from goldfish.report.turns import percentile_turn

COMBAT_POLICY = (
    "After the main phase, every creature that can attack does: untapped, no summoning sickness unless it has haste, "
    "not a defender. Nobody blocks. Each attacker hits the opponent closest to losing to its damage (life, poison, or "
    "21 commander damage). Equipment is attached before combat with mana left over from casting (Skullclamp only to a "
    "token it kills, for the cards). All combat damage is "
    "dealt at once, then the triggers it sets off. Team pumps and X spells that kill are held for the turn they knock "
    "an opponent out."
)
DEFINITION = (
    "the turn every opponent is out: from combat damage (nobody blocks), commander damage, poison, damage and life "
    "loss aimed at opponents, an alternate win the tool can read, drawing from an empty library after being milled, or "
    "a card that makes a player lose. Opponents start at {life} life and never gain life, block or interact."
)


def kill_clock_summary(res: dict, settings: Settings) -> dict:
    kill = res["kill"].astype(int)
    n = len(kill)
    H = settings.horizon
    killed = kill > 0
    how = {}
    for code, label in KILL_LABELS.items():
        share = float((res["kill_how"][killed] == code).sum()) / max(1, int(killed.sum()))
        if share:
            how[label] = round(100 * share, 1)
    return {
        "opponents": settings.opponents,
        "starting_life": STARTING_LIFE,
        "all_out_by_turn_pct": [round(100 * float(((kill > 0) & (kill <= t)).mean()), 2) for t in range(1, H + 1)],
        "first_out_by_turn_pct": [round(100 * float((res["opp_out"][:, t - 1] > 0).mean()), 2) for t in range(1, H + 1)],
        "life_lost_by_turn": [round(float(x), 1) for x in res["opp_life_lost"].mean(axis=0)],
        "median": percentile_turn(kill, 0.5),
        "p25": percentile_turn(kill, 0.25),
        "p75": percentile_turn(kill, 0.75),
        "never_pct": round(100 * float((~killed).sum()) / n, 2),
        "how": how,
        "definition": DEFINITION.format(life=STARTING_LIFE),
    }
