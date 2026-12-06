"""Plain test cards and deck variants for the what-if experiments."""

from __future__ import annotations

import dataclasses

import numpy as np

from goldfish.cards.build import build_card_model
from goldfish.cards.model import CardModel
from goldfish.deck.model import Deck


def _test_record(name, type_line, cost, oracle, cmc, produced=None) -> dict:
    rec = {
        "name": name, "layout": "normal", "type_line": type_line, "mana_cost": cost, "oracle_text": oracle,
        "cmc": float(cmc), "colors": [], "color_identity": [], "legal_commander": "legal",
    }
    if produced:
        rec["produced_mana"] = list(produced)
    return rec


TEST_ROCK = _test_record("Test card: 2 mana rock", "Artifact", "{2}", "{T}: Add {C}.", 2, ["C"])
TEST_SPELL = _test_record("Test card: 3 mana spell", "Sorcery", "{3}", "", 3)
TEST_DRAW = _test_record("Test card: draw two", "Sorcery", "{3}", "Draw two cards.", 3)


def plain_spell(mana_value: float) -> dict:
    """A test card with no text costing the same generic mana: what a card's
    slot is worth with nothing in it."""
    mv = max(0, int(round(mana_value)))
    return _test_record(f"Test card: plain {mv} mana spell", "Sorcery", f"{{{mv}}}", "", mv)


def experiment_card_model(rec: dict, identity: int) -> CardModel:
    m = build_card_model(rec, identity)
    m.notes = list(m.notes) + ["test card used only in what-if experiments"]
    return m


def make_variant(deck: Deck, slots: np.ndarray, out: list[int], add: list[CardModel], name: str):
    """A copy of the deck where each card in `out` gives its library slot to the
    matching card in `add`. Card ids are kept and new cards are appended, so the
    variant shuffles exactly like the base deck everywhere else."""
    if len(out) != len(add):
        raise ValueError("a swap needs as many cards in as out")
    cards = list(deck.cards)
    counts = dict(deck.counts)
    new_ids = []
    for m in add:
        cid = next((i for i, c in enumerate(cards) if c.name == m.name), None)
        if cid is None:
            cards.append(m)
            cid = len(cards) - 1
        new_ids.append(cid)
        counts[m.name] = counts.get(m.name, 0) + 1
    slots = np.array(slots, copy=True)
    taken: set[int] = set()
    for o, n in zip(out, new_ids):
        idx = next(i for i in range(len(slots) - 1, -1, -1) if slots[i] == o and i not in taken)
        taken.add(idx)
        slots[idx] = n
        counts[cards[o].name] -= 1
    counts = {k: v for k, v in counts.items() if v > 0}
    variant = dataclasses.replace(
        deck, name=name, cards=cards, library=slots.tolist(), counts=counts, warnings=[], unmatched=[], excluded=[], hints=[]
    )
    return variant, slots
