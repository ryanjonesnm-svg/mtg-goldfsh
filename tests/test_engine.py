import numpy as np
import pytest

from conftest import settings
from goldfish import engine
from goldfish.compare import align, compare_results
from goldfish.config import Milestone
from goldfish.engine import Game, MulliganPolicy, prepare
from goldfish.mana import U

CAST_CMD = Milestone("cmd", "commander", "cast", cards=["Blue Commander"])


def run(deck, s, workers=1):
    return engine.run([prepare(deck, s)], s, s.seed, s.iterations, workers)[0]


def test_all_islands_cast_one_blue_drop_on_turn_one(make_deck):
    deck = make_deck(["1 Blue Commander", "99 Island"], commander=["Blue Commander"])
    s = settings(milestones=[CAST_CMD], iterations=300)
    res = run(deck, s)
    assert (res["milestones"][:, 0] == 1).all()
    assert (res["mana"][:, 0] == 1).all()
    assert (res["drop"]).all()


def test_zero_lands_never_casts(make_deck):
    deck = make_deck(["1 Colourless Boss", "99 Bear"], commander=["Colourless Boss"])
    s = settings(milestones=[Milestone("cmd", "c", "cast", cards=["Colourless Boss"])], iterations=200)
    res = run(deck, s)
    assert (res["milestones"] == 0).all()
    assert (res["mana"] == 0).all() and (res["spent"] == 0).all() and not res["drop"].any()


def test_wu_commander_never_cast_off_plains_only(make_deck):
    deck = make_deck(["1 Azorius Boss", "99 Plains"], commander=["Azorius Boss"])
    s = settings(milestones=[Milestone("cmd", "c", "cast", cards=["Azorius Boss"])], iterations=100)
    res = run(deck, s)
    assert (res["milestones"] == 0).all()
    # From turn 4 on the total is affordable but the colours are not: colour screw,
    # and one Island (blue) is exactly what would unlock the commander.
    assert (res["cscrew"][:, 3:] == U).all()
    assert not res["cscrew"][:, :3].any()
    assert (res["stall"][:, :3] == engine.STALL_EXPENSIVE).all()
    assert (res["stall"][:, 3:] == engine.STALL_COLOUR).all()


def test_seeded_runs_are_reproducible_and_split_independent(make_deck):
    deck = make_deck(["1 Azorius Boss", "20 Plains", "18 Island", "1 Sol Ring", "1 Azorius Signet", "1 Divination", "57 Bear"], commander=["Azorius Boss"])
    s = settings(milestones=[Milestone("cmd", "c", "cast", cards=["Azorius Boss"])], iterations=240)
    a = run(deck, s, workers=1)
    b = run(deck, s, workers=1)
    c = run(deck, s, workers=2)
    for k in a:
        assert np.array_equal(a[k], b[k]), k
        assert np.array_equal(a[k], c[k]), k
    s2 = settings(milestones=s.milestones, iterations=240, seed=8)
    d = run(deck, s2)
    assert not np.array_equal(a["mana"], d["mana"])


def test_mulligan_stage_sizes():
    multi = MulliganPolicy(settings(game="multiplayer"))
    assert [multi.hand_size(i) for i in range(4)] == [7, 7, 6, 5]
    assert multi.ranges == [(3, 5), (2, 5), (2, 4)]
    two = MulliganPolicy(settings(game="two_player"))
    assert [two.hand_size(i) for i in range(3)] == [7, 6, 5]


def test_mulligan_bottoms_toward_target(make_deck):
    # All-land deck: the first seven (7 lands) fails 3-5, free seven fails 2-5,
    # then six cards keeps nothing... until 5 or fewer, always kept.
    deck = make_deck(["1 Blue Commander", "99 Island"], commander=["Blue Commander"])
    s = settings()
    prep = prepare(deck, s)
    g = Game(prep, s, MulliganPolicy(s), np.random.default_rng(1))
    hand = g.opening_hand()
    assert g.mulligans == 3 and len(hand) == 5
    assert len(g.library) == 99 - 5


def test_first_draw_rules(make_deck):
    deck = make_deck(["1 Blue Commander", "99 Island"], commander=["Blue Commander"])
    out = engine.allocate_results(1, 1, 0, len(deck.cards))
    for game_mode, on_play, expect_seen in (("multiplayer", True, 8), ("two_player", True, 7), ("two_player", False, 8)):
        s = settings(game=game_mode, on_the_play=on_play, horizon=1, screw_turn=1, flood_turn=1, keep_lands=[(0, 7)])
        g = Game(prepare(deck, s), s, MulliganPolicy(s), np.random.default_rng(3))
        g.play(out, 0)
        assert g.cards_seen == expect_seen, (game_mode, on_play)


def test_fetch_finds_a_typed_land_and_thins(make_deck):
    deck = make_deck(["1 Azorius Boss", "1 Flooded Strand", "10 Island", "88 Bear"], commander=["Azorius Boss"])
    s = settings(keep_lands=[(0, 7)], horizon=1, screw_turn=1, flood_turn=1)
    g = Game(prepare(deck, s), s, MulliganPolicy(s), np.random.default_rng(0))
    g.opening_hand()
    strand = deck.cid("Flooded Strand")
    g.hand = [strand]
    before = len(g.library)
    g.play_land(strand, 0)
    assert [g.cards[p.cid].name for p in g.battlefield] == ["Island"]
    assert not g.battlefield[0].tapped
    assert len(g.library) == before - 1


def test_paired_compare_of_identical_decks_is_exactly_zero(make_deck):
    lines = ["1 Azorius Boss", "20 Plains", "18 Island", "1 Sol Ring", "1 Divination", "59 Bear"]
    a = make_deck(lines, commander=["Azorius Boss"])
    b = make_deck(lines, commander=["Azorius Boss"])
    s = settings(milestones=[Milestone("cmd", "c", "cast", cards=["Azorius Boss"])], iterations=200)
    sa, sb, paired, diff = align(a, b)
    assert paired and diff["only_in_a"] == [] and diff["only_in_b"] == []
    ra, rb = engine.run([prepare(a, s, sa), prepare(b, s, sb)], s, s.seed, s.iterations, 1)
    for k in ra:
        assert np.array_equal(ra[k], rb[k]), k
    cmp = compare_results(ra, rb, s, paired, MulliganPolicy(s))
    assert all(row["diff"] == 0 and row["ci95"] == 0 for row in cmp["deck"])


def test_alignment_keeps_shared_cards_in_place(make_deck):
    a = make_deck(["1 Azorius Boss", "20 Plains", "18 Island", "1 Sol Ring", "60 Bear"], commander=["Azorius Boss"])
    b = make_deck(["1 Azorius Boss", "20 Plains", "18 Island", "1 Arcane Signet", "60 Bear"], commander=["Azorius Boss"])
    sa, sb, paired, diff = align(a, b)
    assert paired and len(sa) == len(sb) == 99
    assert diff["only_in_a"] == [("Sol Ring", 1)] and diff["only_in_b"] == [("Arcane Signet", 1)]
    names_a = [a.cards[c].name for c in sa]
    names_b = [b.cards[c].name for c in sb]
    mismatches = [(x, y) for x, y in zip(names_a, names_b) if x != y]
    assert mismatches == [("Sol Ring", "Arcane Signet")]


def test_unpaired_when_sizes_differ(make_deck):
    a = make_deck(["1 Azorius Boss", "99 Plains"], commander=["Azorius Boss"])
    b = make_deck(["1 Azorius Boss", "1 Blue Commander", "98 Plains"], commander=["Azorius Boss", "Blue Commander"])
    _, _, paired, _ = align(a, b)
    assert not paired


def test_milestone_card_missing_from_deck_is_an_error(make_deck):
    deck = make_deck(["1 Blue Commander", "99 Island"], commander=["Blue Commander"])
    s = settings(milestones=[Milestone("x", "x", "cast", cards=["Sol Ring"])])
    with pytest.raises(ValueError, match="not in deck"):
        prepare(deck, s)
