"""What every route shares: the data loaders, the job queue and the server's options."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from goldfish.server.jobs import Jobs
from goldfish.server.loaders import CardData, ComboData


@dataclass
class AppState:
    cards: CardData
    combos: ComboData
    jobs: Jobs
    scripts_dir: str | None = None  # Tier 3 card scripts, chosen by whoever starts the server
    workers: int | None = None  # simulation processes; None means one per CPU


def _app_state(request: Request) -> AppState:
    return request.app.state.goldfish


# A route parameter of this type receives the app's state.
State = Annotated[AppState, Depends(_app_state)]


@contextmanager
def unprocessable():
    """A ValueError raised inside (a bad deck or setting) becomes a 422 response."""
    try:
        yield
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
