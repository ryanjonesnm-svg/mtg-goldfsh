"""The bodies of long jobs: a deck check, a comparison and a data refresh.

Each takes the job first (for progress) and returns the result the page shows."""

from __future__ import annotations

import time

from goldfish import engine
from goldfish.advice import check_and_advise
from goldfish.check.on_track import milestone_status
from goldfish.compare.paired import align, compare_results
from goldfish.config.settings import Settings
from goldfish.data.scryfall import CardIndex
from goldfish.data.spellbook import DOWNLOAD_MB as SPELLBOOK_MB
from goldfish.deck.model import Deck
from goldfish.report.build import SCRYFALL_CREDIT
from goldfish.server.jobs import Job
from goldfish.server.loaders import COMBO_WAIT_SECONDS
from goldfish.server.state import AppState


def check_job(job: Job, state: AppState, deck: Deck, settings: Settings, index: CardIndex, experiments: bool) -> dict:
    started = time.time()
    if state.combos.state == "loading":
        job.progress(f"Downloading Commander Spellbook combo data for the first time (about {SPELLBOOK_MB} MB)", 0, 1)
    combo_index, combos_note = state.combos.get(wait=COMBO_WAIT_SECONDS)
    job.progress("Starting", 0, 1)
    report = check_and_advise(deck, settings, index, state.workers, job.progress, experiments=experiments,
                              combos=combo_index, combos_note=combos_note)
    report["settings"]["elapsed_seconds"] = round(time.time() - started, 2)
    report["milestone_settings"] = [m.as_dict() for m in settings.milestones]
    return report


def compare_job(job: Job, state: AppState, a: Deck, b: Deck, settings: Settings) -> dict:
    slots_a, slots_b, paired, diff = align(a, b)
    prep_a = engine.prepare(a, settings, slots_a, missing_ok=True)
    prep_b = engine.prepare(b, settings, slots_b, missing_ok=True)
    policy = engine.MulliganPolicy(settings)
    res_a, res_b = engine.run([prep_a, prep_b], settings, settings.seed, settings.iterations, state.workers,
                              lambda done, total: job.progress("Simulating both decks", done, total))
    return {
        "name_a": a.name,
        "name_b": b.name,
        "comparison": compare_results(res_a, res_b, settings, paired, policy),
        "diff": dict(diff),
        "status_a": milestone_status(res_a, settings),
        "status_b": milestone_status(res_b, settings),
        "warnings_a": [w.as_dict() for w in a.warnings],
        "warnings_b": [w.as_dict() for w in b.warnings],
        "settings": {"seed": settings.seed, "iterations": settings.iterations, "horizon_turns": settings.horizon, "game": settings.game,
                     "on_track_pct": settings.on_track_pct, "bracket": settings.bracket, "on_track_basis": settings.on_track_basis},
        "credit": SCRYFALL_CREDIT,
    }


def refresh_job(job: Job, state: AppState) -> dict:
    cards, combos = state.cards, state.combos
    job.progress("Downloading Scryfall card data", 0, 2)
    cards.refresh(force=True)
    if cards.error:
        raise ValueError(f"card data refresh failed: {cards.error}")
    job.progress("Downloading Commander Spellbook combo data", 1, 2)
    combos.refresh(force=True)
    return {**cards.public(), **combos.public()}
