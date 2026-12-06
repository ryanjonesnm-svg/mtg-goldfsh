"""Cutting cards for test cards, played over the base run's shuffles.

A swap takes one library copy of each card it cuts and puts a test card in
that slot (goldfish.check.variants), so the variant shuffles exactly like the
deck and every difference is the swap, not luck. The replacement depends on
what is being measured:

- "like" (lowering): a card of the same job with nothing special about it. Ramp
  becomes a plain 2 mana rock, card draw a plain draw two, a land a basic of the
  colour the deck needs most, and anything else a plain spell of the same mana
  value that does nothing. So a cut shows the most it can slow the deck; a
  weaker real card in its place slows it less.
- "blank" (consistency and power): a plain spell of the same mana value that
  does nothing, so a cut shows what the card itself does for the plan.
- "rock" and "draw" (consistency and power): a plain 2 mana rock or a plain
  draw two, as in the check's own experiments, for the cards that do nothing."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from goldfish import engine
from goldfish.cards import roles
from goldfish.cards.model import CardModel
from goldfish.check.experiments import basic_land, colour_demand
from goldfish.check.variants import TEST_DRAW, TEST_ROCK, experiment_card_model, make_variant, plain_spell
from goldfish.config.settings import Settings
from goldfish.data.scryfall import CardIndex
from goldfish.deck.model import Deck


@dataclass
class Swap:
    """Cut one library copy of each card in `out` and put the matching test card in its slot."""

    key: str
    out: list[int]
    add: list[CardModel] = field(default_factory=list)


class Replacements:
    """The test card that takes a cut card's slot, made once per kind."""

    def __init__(self, deck: Deck, index: CardIndex, style: str):
        self.deck, self.index, self.style = deck, index, style
        self._made: dict[str, CardModel] = {}

    def _model(self, key: str, rec: dict | None = None, model: CardModel | None = None) -> CardModel:
        if key not in self._made:
            self._made[key] = model if model is not None else experiment_card_model(rec, self.deck.identity)
        return self._made[key]

    def _land(self) -> CardModel:
        demand = colour_demand(self.deck)
        top = max(demand, key=lambda b: demand[b])
        model = basic_land(self.index, self.deck, top)
        return self._model("land", rec=plain_spell(0)) if model is None else self._model("land", model=model)

    def for_card(self, cid: int) -> CardModel:
        if self.style == "rock":
            return self._model("rock", TEST_ROCK)
        if self.style == "draw":
            return self._model("draw", TEST_DRAW)
        card = self.deck.cards[cid]
        if self.style == "blank":
            rec = plain_spell(card.mana_value)
            return self._model(rec["name"], rec)
        if card.is_land:
            return self._land()
        if card.role in roles.RAMP_ROLES or card.role == roles.RITUAL:
            return self._model("rock", TEST_ROCK)
        if card.role == roles.CARD_DRAW:
            return self._model("draw", TEST_DRAW)
        rec = plain_spell(card.mana_value)
        return self._model(rec["name"], rec)


def in_library(deck: Deck, cid: int) -> bool:
    return cid in deck.library


def play(deck: Deck, settings: Settings, swaps: list[Swap], games: int, workers: int | None, say, phase: str) -> list[tuple[Deck, dict]]:
    """Each swap's variant deck and its results over the first `games` games
    of the base run's shuffles (the same seed, game for game)."""
    if not swaps:
        return []
    slots = np.asarray(deck.library)
    variants = [make_variant(deck, slots, s.out, s.add, f"{deck.name} ({s.key})") for s in swaps]
    preps = [engine.prepare(v, settings, vslots, missing_ok=True) for v, vslots in variants]
    results = engine.run(preps, settings, settings.seed, games, workers, lambda d, t: say(phase, d, t))
    return [(v, r) for (v, _), r in zip(variants, results)]
