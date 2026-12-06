"""The deck check, then the advice for the player's goal."""

from __future__ import annotations

from goldfish.advice.assess import assess
from goldfish.advice.consistency import consistency
from goldfish.advice.goals import LABELS, QUESTION
from goldfish.advice.lower import lower
from goldfish.advice.method import method_notes
from goldfish.advice.power import power
from goldfish.advice.scorecard import scorecard
from goldfish.check.run import CheckRun, Progress, run_check_parts
from goldfish.config.settings import Settings
from goldfish.data.scryfall import CardIndex
from goldfish.data.spellbook import ComboIndex
from goldfish.deck.model import Deck


def check_and_advise(
    deck: Deck,
    settings: Settings,
    index: CardIndex,
    workers: int | None = None,
    progress: Progress | None = None,
    experiments: bool = True,
    combos: ComboIndex | None = None,
    combos_note: str | None = None,
) -> dict:
    """run_check, with an "advice" section for settings.goal. experiments=False
    also skips the advice's own measurements, leaving the rules and the lists."""
    run = run_check_parts(deck, settings, index, workers, progress, experiments, combos, combos_note)
    run.report["advice"] = advise(run, deck, index, combos, workers, progress, measured=experiments)
    return run.report


def advise(run: CheckRun, deck: Deck, index: CardIndex, combos: ComboIndex | None = None, workers: int | None = None,
           progress: Progress | None = None, measured: bool = True) -> dict:
    say = progress or (lambda phase, done, total: None)
    settings = run.settings
    goal = settings.goal
    out = {"goal": goal, "label": LABELS[goal], "question": QUESTION, "aim_bracket": settings.goal_bracket, "seed": settings.seed,
           "scorecard": scorecard(run)}
    if goal == "lower":
        out.update(lower(run, deck, index, workers, say, measured))
    elif goal == "consistency":
        out.update(consistency(run, deck, index, workers, say, measured))
    elif goal == "power":
        out.update(power(run, deck, index, combos, workers, say, measured))
    else:
        out.update(assess(run))
    out["method"] = method_notes(goal)
    say("Done", 1, 1)
    return out
