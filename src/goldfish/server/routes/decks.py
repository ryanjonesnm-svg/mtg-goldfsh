"""Importing a deck from a link, and loading a decklist."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from goldfish.deck.importers.http import ImportFailed
from goldfish.deck.importers.sites import import_url, site_table
from goldfish.server.builders import build_from, deck_summary
from goldfish.server.schemas import DeckIn, ImportIn
from goldfish.server.state import State, unprocessable

router = APIRouter(prefix="/api")


@router.get("/sites")
def sites() -> list[dict]:
    return site_table()


@router.post("/import")
def import_deck(body: ImportIn) -> dict:
    try:
        return import_url(body.url).as_dict()
    except ImportFailed as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/deck")
def load_deck(body: DeckIn, state: State) -> dict:
    index = state.cards.require()
    with unprocessable():
        deck = build_from(body, index, state.scripts_dir)
    combo_index, _note = state.combos.get()
    return deck_summary(deck, combo_index)
