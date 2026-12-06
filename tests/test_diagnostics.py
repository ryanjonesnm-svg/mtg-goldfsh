"""Per turn diagnostics recorded by the engine: stall reasons, hand by role, first seen and first cast."""

import numpy as np

from conftest import settings
from goldfish import engine
from goldfish.config import Milestone
from goldfish.engine import ROLE_INDEX, prepare

CMD = Milestone("cmd", "commander", "cast", cards=["Blue Commander"])


def run(deck, s):
    return engine.run([prepare(deck, s)], s, s.seed, s.iterations, 1)[0]


def test_empty_hand_stalls_after_the_commander(make_deck):
    deck = make_deck(["1 Blue Commander", "99 Island"], commander=["Blue Commander"])
    s = settings(milestones=[CMD], iterations=50)
    res = run(deck, s)
    assert (res["stall"][:, 0] == engine.STALL_NONE).all()  # the commander is cast on turn 1
    assert (res["stall"][:, 1:] == engine.STALL_EMPTY).all()  # then only lands in hand
    cid = deck.cid("Blue Commander")
    assert (res["seen"][:, cid] == 1).all() and (res["cast"][:, cid] == 1).all()
    assert (res["hand_roles"][:, :, ROLE_INDEX["removal"]] == 0).all()


def test_held_removal_is_recorded_as_a_held_stall_and_stuck_in_hand(make_deck):
    deck = make_deck(["1 Blue Commander", "60 Island", "39 Swords to Plowshares"], commander=["Blue Commander"])
    s = settings(milestones=[CMD], iterations=200)
    res = run(deck, s)
    swords = deck.cid("Swords to Plowshares")
    held = res["hand_roles"][:, :, ROLE_INDEX["removal"]]
    later = res["stall"][:, 1:]
    # After turn 1 nothing is ever cast: the reason is held cards whenever a Swords is in hand.
    assert ((later == engine.STALL_HELD) == (held[:, 1:] > 0)).all()
    assert ((later == engine.STALL_EMPTY) == (held[:, 1:] == 0)).all()
    assert (res["cast"][:, swords] == 0).all()  # removal is never cast in a goldfish
    assert (res["seen"][:, swords] > 0).mean() > 0.9


def test_seen_counts_draws_on_the_turn_they_happen(make_deck):
    deck = make_deck(["1 Blue Commander", "98 Island", "1 Divination"], commander=["Blue Commander"])
    s = settings(milestones=[CMD], iterations=300, horizon=12)
    res = run(deck, s)
    div = deck.cid("Divination")
    seen, cast = res["seen"][:, div], res["cast"][:, div]
    assert ((seen >= 0) & (seen <= 12)).all()
    both = (seen > 0) & (cast > 0)
    assert both.any() and (cast[both] >= np.maximum(seen[both], 3)).all()  # never cast before it is held, or before 3 lands
