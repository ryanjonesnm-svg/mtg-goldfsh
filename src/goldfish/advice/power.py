"""Raising the deck's power level within (or up to) a bracket: winning
sooner, judged by the average winning turn and the share of games won by the
bracket's turn.

1. Over the bracket already: the cuts its rules require come first.
2. The deck check's experiments that bring the average win at least
   MIN_POWER_GAIN_TURNS sooner without making a milestone meaningfully less
   reliable, inside the land count the player wants. Swapping interaction for
   rocks is left out: a goldfish sees only what interaction costs.
3. Cards that do nothing measurable (goldfish.advice.idle_cards), swapped
   together for plain 2 mana rocks, judged on how soon the deck wins.
4. What the bracket still allows, listed and not played: Game Changers in the
   deck's colours, two-card combos one card away (bracket 3 and up), and the
   room left under the bracket's speed limit.
5. A pointer to the consistency goal when the check found a problem there."""

from __future__ import annotations

from goldfish.advice.consistency import HELPFUL_AREAS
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
from goldfish.advice.measures import change_text
from goldfish.advice.recommendation import recommendation
from goldfish.advice.room import over_bracket, room_to_add, speed_room
from goldfish.advice.thresholds import MIN_POWER_GAIN_TURNS
from goldfish.brackets import BRACKET_NAMES
from goldfish.brackets.criteria import MIN_TURNS
from goldfish.check.run import CheckRun
from goldfish.data.scryfall import CardIndex
from goldfish.data.spellbook import ComboIndex
from goldfish.deck.model import Deck
from goldfish.report.static import static_stats

SKIP_EXPERIMENTS = ("removal_for_rocks",)  # a goldfish sees only what interaction costs, never what it is worth
STYLES = ("rock",)


def _land_step(exp_id: str) -> int | None:
    return int(exp_id.removeprefix("lands_")) if exp_id.startswith("lands_") else None


def _win_turn(exp: dict) -> dict | None:
    return next((m for m in exp["deck"] if m["key"] == "win_turn"), None)


def faster_experiments(ck: dict, lands: int, land_range: tuple[int, int] | None) -> tuple[list[dict], list[str]]:
    """The check's experiments that bring the average win at least
    MIN_POWER_GAIN_TURNS sooner, the most first, each with the milestones it
    makes meaningfully less reliable; and those left out for leaving the land
    count the player wants."""
    rows, outside = [], []
    for exp in ck["experiments"]:
        if exp["id"] in SKIP_EXPERIMENTS:
            continue
        wt = _win_turn(exp)
        if wt is None or not wt["significant"] or wt["diff"] > -MIN_POWER_GAIN_TURNS:
            continue
        step = _land_step(exp["id"])
        if step is not None and land_range is not None and not land_range[0] <= lands + step <= land_range[1]:
            outside.append(f"{exp['title']} ({lands + step} lands)")
            continue
        on_track = [r["on_track"] | {"label": r["label"]} for r in exp["milestones"] if r.get("on_track")]
        rows.append({"id": exp["id"], "title": exp["title"], "description": exp["description"], "games": exp["games"],
                     "win_turn": wt, "worse": [m for m in on_track if m["meaningful"] and m["diff"] < 0],
                     "better": [m for m in on_track if m["meaningful"] and m["diff"] > 0]})
    rows.sort(key=lambda r: r["win_turn"]["diff"])
    return rows, outside


def _on_track_text(m: dict) -> str:
    return f"\"{m['label']}\" {m['metric']}: {m['a']:.1f}% to {m['b']:.1f}% of games ({m['diff']:+.1f} points)"


def _experiment_recs(rows: list[dict], outside: list[str], ran: bool, want: str | None) -> list[dict]:
    recs = []
    for r in rows:
        wt = r["win_turn"]
        detail = f"{r['description'][:1].upper()}{r['description'][1:]}. Over {r['games']} games, {change_text(wt)}."
        if r["better"]:
            detail += " Also more reliable: " + "; ".join(_on_track_text(m) for m in r["better"]) + "."
        if r["worse"]:
            detail += " But less reliable: " + "; ".join(_on_track_text(m) for m in r["worse"]) + ". A trade-off, not a free gain."
        recs.append(recommendation("info" if r["worse"] else "swap", f"{r['title']}: wins {-wt['diff']:.2f} turns sooner on average",
                                   detail, basis="check"))
    if outside:
        recs.append(recommendation("info", f"Faster, but outside the {want} lands you want",
                                   "These deck check experiments bring the win sooner but leave your land range, so they are not "
                                   "suggested: " + "; ".join(outside) + ".", basis="check"))
    if ran and not rows and not outside:
        recs.append(recommendation("keep", "The deck check's changes do not make it win sooner",
                                   f"None of its experiments (land count, colours, card draw, tutors) brought the average win "
                                   f"{MIN_POWER_GAIN_TURNS:g} turns or more sooner.", basis="check"))
    return recs


def _win_measures(m: dict) -> list[dict]:
    return [x for x in (m.get("win_turn"), m.get("win_by")) if x]


def _package_rec(pkg: dict, target: int, limit_turn: int | None) -> dict:
    better, _ = package_changes(pkg, _win_measures)
    _, worse = package_changes(pkg)
    detail = (f"{IDLE_INTRO} Swapped together for {pkg['replaced_by_words']} ({pkg['games']} games): "
              + ("; ".join(better) if better else "the win came no sooner outside its interval") + ".")
    if worse:
        detail += " Worse: " + "; ".join(worse) + "."
    detail += too_fast_note(pkg, target, limit_turn) + IDLE_KEEP_NOTE
    return recommendation("swap" if better else "info", "Cards that do nothing measurable for your plan", detail, pkg["cards"],
                          basis="measured")


def _consistency_pointer(ck: dict) -> dict | None:
    problems = [f["title"] for f in ck["findings"] if f["area"] in HELPFUL_AREAS and f["severity"] == "problem"]
    if not problems:
        return None
    return recommendation("info", "The deck check also found consistency problems",
                          "; ".join(problems) + ". Ask how to make it more consistent to see those changes.", basis="check")


def power(run: CheckRun, deck: Deck, index: CardIndex, combos: ComboIndex | None, workers, say, measured: bool) -> dict:
    ck = run.report["check"]
    b = ck["bracket"]
    settings = run.settings
    target, why = target_bracket("power", settings.goal_bracket, settings.bracket, b["estimate"])
    limit_turn = MIN_TURNS.get(target)
    recs: list[dict] = []
    if (over := over_bracket(deck, b, run.combos, target, "power")) is not None:
        recs.append(over)
    if not b["speed"]["measured"]:
        recs.append(recommendation("warning", "How soon the deck wins is not measured",
                                   "Power is judged by how soon the deck wins, and no milestone is marked as how the deck wins. "
                                   "Mark one on the strategy step.", basis="check"))
    faster, outside = faster_experiments(ck, static_stats(deck)["lands"], settings.land_range)
    recs.extend(_experiment_recs(faster, outside, bool(ck["experiments"]), settings.land_range_text if settings.land_range else None))
    idle = {"rows": [], "packages": [], "partly_read": [], "games": 0}
    if measured:
        idle = measure_idle(run, deck, index, limit_turn, STYLES, workers, say)
        if idle["packages"]:
            recs.append(_package_rec(idle["packages"][0], target, limit_turn))
        elif idle["rows"]:
            recs.append(pulling_weight_rec(idle["rows"]))
        if (unread := unread_rec(idle["partly_read"])) is not None:
            recs.append(unread)
    room_recs, gcs, away = room_to_add(deck, index, combos, b, target)
    recs.extend(room_recs)
    if (speed := speed_room(b, target, "power")) is not None:
        recs.append(speed)
    if (pointer := _consistency_pointer(ck)) is not None:
        recs.append(pointer)
    return {
        "target_bracket": target,
        "target_name": BRACKET_NAMES[target],
        "target_reason": why,
        "speed_turn": limit_turn,
        "faster": [{k: r[k] for k in ("id", "title", "description", "games", "win_turn")} | {"trade_off": bool(r["worse"])}
                   for r in faster],
        "swaps": idle["rows"],
        "swap_games": idle["games"],
        "packages": idle["packages"],
        "partly_read": idle["partly_read"],
        "game_changers": gcs,
        "one_card_away": away,
        "combos_checked": combos is not None,
        "measured": measured,
        "recommendations": recs,
    }
