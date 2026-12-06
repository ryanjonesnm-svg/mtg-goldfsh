"""Making the deck more consistent within a bracket: reaching the player's
milestones by their target turns in more games, judged by the milestones and
not by how soon the deck wins.

1. Over the bracket already: the cuts its rules require come first.
2. The deck check's findings for lands, colours, card draw and tutors, each
   from an experiment over the same shuffles: the problems, and the changes
   that raise an on-track rate without lowering another. Interaction is left
   out: a goldfish sees only what it costs.
3. Cards that do nothing measurable (goldfish.advice.idle_cards), swapped
   together for plain 2 mana rocks and for plain draw twos; the one that helps
   the milestones more is recommended.
4. A caution when the deck is near or over the bracket's speed: a more
   reliable deck also wins early more often."""

from __future__ import annotations

from goldfish.advice.goals import target_bracket
from goldfish.advice.idle_cards import (
    IDLE_INTRO,
    IDLE_KEEP_NOTE,
    measure_idle,
    package_changes,
    pulling_weight_rec,
    too_fast_note,
    unread_rec,
)
from goldfish.advice.recommendation import recommendation
from goldfish.advice.room import over_bracket, speed_room
from goldfish.brackets import BRACKET_NAMES
from goldfish.brackets.criteria import MIN_TURNS
from goldfish.check.run import CheckRun
from goldfish.data.scryfall import CardIndex
from goldfish.deck.model import Deck

HELPFUL_AREAS = ("lands", "colours", "cards", "tutors")  # not interaction: a goldfish cannot value it
STYLES = ("rock", "draw")


def _helps(exp: dict) -> bool:
    """The experiment meaningfully raises an on-track rate and lowers none."""
    rows = [r["on_track"] for r in exp["milestones"] if r.get("on_track")]
    return any(m["meaningful"] and m["diff"] > 0 for m in rows) and not any(m["meaningful"] and m["diff"] < 0 for m in rows)


def from_check(ck: dict) -> list[dict]:
    """The check's findings on lands, colours, card draw and tutors that point to a change, then what already works."""
    exps = {e["id"]: e for e in ck["experiments"]}
    recs = []
    for f in ck["findings"]:
        if f["area"] not in HELPFUL_AREAS:
            continue
        helps = any(_helps(exps[i]) for i in f["experiments"] if i in exps)
        if f["severity"] in ("problem", "warning") or (f["severity"] == "info" and helps):
            recs.append(recommendation("swap", f["title"], f["detail"], basis="check"))
    fine = [f["title"] for f in ck["findings"] if f["severity"] == "ok"]
    if fine:
        recs.append(recommendation("keep", "Already working", "; ".join(fine) + ".", basis="check"))
    return recs


def _milestones(measures: dict) -> list[dict]:
    return measures.get("milestones", [])


def _gain(pkg: dict) -> tuple:
    """How much a package helps the milestones: measures better less measures
    worse, then the on-track points gained, then the turns saved."""
    rows = _milestones(pkg["measures"])
    moved = [x for x in rows if x["effect"] != 0]
    return (sum(x["effect"] for x in moved), sum(x["diff"] for x in moved if x["unit"] == "%"),
            -sum(x["diff"] for x in moved if x["unit"] == "turns"))


def _package_rec(packages: list[dict], target: int, limit_turn: int | None) -> dict:
    best = max(packages, key=_gain)
    parts = []
    for pkg in packages:
        better, worse = package_changes(pkg, _milestones)
        said = "; ".join(better) if better else "no milestone moved outside its interval"
        if worse:
            said += ". Worse: " + "; ".join(worse)
        parts.append(f"for {pkg['replaced_by_words']}, {said}")
    detail = f"{IDLE_INTRO} Swapped together ({best['games']} games): " + "; and ".join(parts) + "."
    helps = _gain(best)[0] > 0
    if helps:
        others = [p for p in packages if p is not best]
        if others and _gain(others[0]) == _gain(best):
            detail += " Both help your milestones about as much."
        else:
            detail += f" {best['replaced_by_words'].capitalize()} help your milestones more."
        side, _ = package_changes(best, lambda m: [x for x in (m.get("win_turn"), m.get("win_by")) if x])
        if side:
            detail += " It also wins sooner: " + "; ".join(side) + "."
        detail += too_fast_note(best, target, limit_turn)
    else:
        detail += " Neither replacement made a milestone more reliable either: the slots are free for what a goldfish cannot see."
    detail += IDLE_KEEP_NOTE
    return recommendation("swap" if helps else "info", "Cards that do nothing measurable for your plan", detail,
                          best["cards"], basis="measured")


def consistency(run: CheckRun, deck: Deck, index: CardIndex, workers, say, measured: bool) -> dict:
    ck = run.report["check"]
    b = ck["bracket"]
    settings = run.settings
    target, why = target_bracket("consistency", settings.goal_bracket, settings.bracket, b["estimate"])
    limit_turn = MIN_TURNS.get(target)
    recs: list[dict] = []
    if (over := over_bracket(deck, b, run.combos, target, "consistency")) is not None:
        recs.append(over)
    recs.extend(from_check(ck))
    idle = {"rows": [], "packages": [], "partly_read": [], "games": 0}
    if measured:
        idle = measure_idle(run, deck, index, limit_turn, STYLES, workers, say)
        if idle["packages"]:
            recs.append(_package_rec(idle["packages"], target, limit_turn))
        elif idle["rows"]:
            recs.append(pulling_weight_rec(idle["rows"]))
        if (unread := unread_rec(idle["partly_read"])) is not None:
            recs.append(unread)
    if (speed := speed_room(b, target, "consistency")) is not None:
        recs.append(speed)
    return {
        "target_bracket": target,
        "target_name": BRACKET_NAMES[target],
        "target_reason": why,
        "speed_turn": limit_turn,
        "swaps": idle["rows"],
        "swap_games": idle["games"],
        "packages": idle["packages"],
        "partly_read": idle["partly_read"],
        "measured": measured,
        "recommendations": recs,
    }
