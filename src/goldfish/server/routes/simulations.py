"""Starting a deck check or a comparison as a job, and polling a job."""

from __future__ import annotations

from functools import partial

from fastapi import APIRouter

from goldfish.server.builders import build_from, settings_from
from goldfish.server.schemas import CheckIn, CompareIn
from goldfish.server.state import State, unprocessable
from goldfish.server.tasks import check_job, compare_job

router = APIRouter(prefix="/api")


@router.post("/check")
def check(body: CheckIn, state: State) -> dict:
    index = state.cards.require()
    with unprocessable():
        deck = build_from(body.deck, index, state.scripts_dir)
        settings = settings_from(body.settings, deck)
    work = partial(check_job, state=state, deck=deck, settings=settings, index=index, experiments=body.experiments)
    return state.jobs.submit("check", work).public()


@router.post("/compare")
def compare(body: CompareIn, state: State) -> dict:
    index = state.cards.require()
    with unprocessable():
        a = build_from(body.deck_a, index, state.scripts_dir)
        b = build_from(body.deck_b, index, state.scripts_dir)
        settings = settings_from(body.settings, a)
    if a.name == b.name:
        a.name, b.name = f"A: {a.name}", f"B: {b.name}"
    work = partial(compare_job, state=state, a=a, b=b, settings=settings)
    return state.jobs.submit("compare", work).public()


@router.get("/jobs/{job_id}")
def job_status(job_id: str, state: State) -> dict:
    return state.jobs.get(job_id).public()
