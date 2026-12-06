"""Engine effects exercised directly: ramp, bounce lands, tutors, Tier 3 scripts."""

import textwrap

import numpy as np

from conftest import settings
from goldfish import engine
from goldfish.cards.scripts import apply_scripts, discover
from goldfish.config import Milestone
from goldfish.engine import Game, MulliganPolicy, prepare


def fresh_game(deck, s=None, seed=0):
    s = s or settings(keep_lands=[(0, 7)], horizon=1, screw_turn=1, flood_turn=1)
    g = Game(prepare(deck, s), s, MulliganPolicy(s), np.random.default_rng(seed))
    g.opening_hand()
    g.hand = []
    g.spent_this_turn = 0
    return g


def names(g, cids):
    return sorted(g.cards[c].name for c in cids)


def test_cultivate_puts_one_land_in_play_tapped_and_one_in_hand(make_deck):
    deck = make_deck(["1 Azorius Boss", "1 Cultivate", "20 Plains", "20 Island", "57 Bear"], commander=["Azorius Boss"])
    g = fresh_game(deck)
    lib_before = len(g.library)
    g.resolve(deck.cid("Cultivate"))
    lands = [p for p in g.battlefield if p.is_land]
    assert len(lands) == 1 and lands[0].tapped
    assert len(g.hand) == 1 and g.cards[g.hand[0]].is_land
    assert len(g.library) == lib_before - 2


def test_bounce_land_returns_a_land_and_floats_its_mana(make_deck):
    deck = make_deck(["1 Azorius Boss", "1 Azorius Chancery", "40 Plains", "58 Bear"], commander=["Azorius Boss"])
    g = fresh_game(deck)
    plains, chancery = deck.cid("Plains"), deck.cid("Azorius Chancery")
    g.put_land(plains)
    g.put_land(chancery)
    assert [g.cards[p.cid].name for p in g.battlefield] == ["Azorius Chancery"]
    assert g.battlefield[0].tapped
    assert g.hand == [plains]
    assert g.floating == [1]  # the Plains was tapped for W in response


def test_bounce_land_alone_returns_itself(make_deck):
    deck = make_deck(["1 Azorius Boss", "1 Azorius Chancery", "40 Plains", "58 Bear"], commander=["Azorius Boss"])
    g = fresh_game(deck)
    g.put_land(deck.cid("Azorius Chancery"))
    assert g.battlefield == [] and g.hand == [deck.cid("Azorius Chancery")]


def test_tutor_finds_the_missing_milestone_card(make_deck):
    deck = make_deck(["1 Azorius Boss", "1 Demonic Tutor", "1 Gilded Lotus", "1 Sol Ring", "40 Island", "56 Bear"], commander=["Azorius Boss"])
    s = settings(keep_lands=[(0, 7)], horizon=1, screw_turn=1, flood_turn=1,
                 milestones=[Milestone("lotus", "lotus", "any_on_battlefield", cards=["Gilded Lotus"])])
    g = fresh_game(deck, s)
    lotus = deck.cid("Gilded Lotus")
    if lotus in g.hand:
        g.hand.remove(lotus)
    if lotus not in g.library:
        g.library.append(lotus)
    g.resolve(deck.cid("Demonic Tutor"))
    assert lotus in g.hand and lotus not in g.library


def test_brainstorm_nets_one_card(make_deck):
    deck = make_deck(["1 Azorius Boss", "1 Brainstorm", "40 Island", "58 Bear"], commander=["Azorius Boss"])
    g = fresh_game(deck)
    before = len(g.library)
    g.resolve(deck.cid("Brainstorm"))
    assert len(g.hand) == 1 and len(g.library) == before - 1


def test_tier3_cost_reduction_script(make_deck, tmp_path):
    (tmp_path / "boss.py").write_text(
        textwrap.dedent(
            """
            CARD = "Azorius Boss"
            DESCRIPTION = "spells cost 2 less"
            def on_resolve(game, cid):
                game.add_cost_reduction(lambda card: 2)
            """
        ),
        encoding="utf-8",
    )
    deck = make_deck(["1 Azorius Boss", "1 Divination", "40 Island", "58 Bear"], commander=["Azorius Boss"])
    assert apply_scripts(deck, discover(tmp_path)) == []
    boss = deck.cards[deck.cid("Azorius Boss")]
    assert boss.tier == 3 and boss.behaviour.startswith("SCRIPT")
    g = fresh_game(deck)
    g.scripts = engine.load_card_scripts(deck)
    island = deck.cid("Island")
    g.put_land(island)
    div = deck.cid("Divination")
    srcs, _ = g.pool()
    assert g._castable_face(div, srcs, g.floating) is None  # {2}{U} off one Island
    g.resolve(deck.cid("Azorius Boss"))
    assert g._castable_face(div, srcs, g.floating) == 0  # now just {U}


def test_script_for_card_not_in_deck_is_reported(make_deck, tmp_path):
    (tmp_path / "x.py").write_text('CARD = "Sol Ring"\n', encoding="utf-8")
    deck = make_deck(["1 Blue Commander", "99 Island"], commander=["Blue Commander"])
    msgs = apply_scripts(deck, discover(tmp_path))
    assert msgs and "not in this deck" in msgs[0]
