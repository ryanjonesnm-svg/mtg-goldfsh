"""The server's status, and refreshing its card and combo data."""

from __future__ import annotations

from functools import partial

from fastapi import APIRouter, HTTPException

from goldfish import __version__, brackets
from goldfish.config.settings import BRACKET_ON_TRACK_PCT, DEFAULT_ON_TRACK_PCT
from goldfish.report.build import SCRYFALL_CREDIT
from goldfish.server.state import State
from goldfish.server.tasks import refresh_job

router = APIRouter(prefix="/api")


@router.get("/status")
def status(state: State) -> dict:
    return {
        "version": __version__,
        **state.cards.public(),
        "loaded_at": state.cards.loaded_at,
        "offline": state.cards.offline,
        "scripts": state.scripts_dir,
        "credit": SCRYFALL_CREDIT,
        "brackets": {str(b): p for b, p in BRACKET_ON_TRACK_PCT.items()},
        "default_on_track_pct": DEFAULT_ON_TRACK_PCT,
        "bracket_names": {str(b): n for b, n in brackets.BRACKET_NAMES.items()},
        "bracket_min_turns": {str(b): n for b, n in brackets.MIN_TURNS.items()},
        **state.combos.public(),
    }


@router.post("/cards/refresh")
def refresh_cards(state: State) -> dict:
    if state.cards.offline:
        raise HTTPException(409, "the server was started with --offline")
    return state.jobs.submit("cards", partial(refresh_job, state=state)).public()
