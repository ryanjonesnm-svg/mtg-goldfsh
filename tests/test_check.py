"""The deck check: on-track verdicts, paired variants, and findings driven by experiments."""

import numpy as np

from conftest import settings
from goldfish import engine
from goldfish.check import (
    TEST_ROCK,
    experiment_card_model,
    make_variant,
    milestone_status,
    run_check,
    verdict,
)
from goldfish.config import BRACKET_ON_TRACK_PCT, DEFAULT_ON_TRACK_PCT, Milestone

FOUR_BY_4 = Milestone("four", "Four mana", "mana_available", amount=4, target_turn=4)


def test_variant_changes_only_the_swapped_slots(make_deck):
    deck = make_deck(["1 Blue Commander", "40 Island", "1 Swords to Plowshares", "58 Bear"], commander=["Blue Commander"])
    slots = np.asarray(deck.library)
    swords = deck.cid("Swords to Plowshares")
    island = deck.cid("Island")
    rock = experiment_card_model(TEST_ROCK, deck.identity)
    v, vslots = make_variant(deck, slots, [swords, deck.cid("Bear")], [rock, deck.cards[island]], "v")
    assert len(vslots) == len(slots)
    changed = np.flatnonzero(vslots != slots)
    assert len(changed) == 2
    assert v.cards[: len(deck.cards)] == deck.cards  # card ids are kept
    assert v.cards[-1].name == rock.name
    assert v.counts["Island"] == 41 and v.counts["Bear"] == 57 and "Swords to Plowshares" not in v.counts
    assert sum(v.counts.values()) == sum(deck.counts.values())


def test_too_few_lands_is_found_by_experiment(make_deck, index):
    deck = make_deck(["1 Blue Commander", "26 Island", "73 Bear"], commander=["Blue Commander"])
    s = settings(milestones=[FOUR_BY_4], iterations=3000, seed=11, bracket=3)  # the 75% bar
    report = run_check(deck, s, index, workers=1)
    ck = report["check"]
    assert ck["verdict"]["status"] == "off_track"
    exps = {e["id"]: e for e in ck["experiments"]}
    plus2 = exps["lands_+2"]["milestones"][0]["on_track"]
    minus2 = exps["lands_-2"]["milestones"][0]["on_track"]
    assert plus2["diff"] > 0 and plus2["meaningful"]
    assert minus2["diff"] < 0
    lands = next(f for f in ck["findings"] if f["area"] == "lands")
    assert lands["severity"] == "problem" and "Too few lands" in lands["title"]
    # Experiments reuse the base run's games, so their baseline matches the headline.
    assert plus2["a"] == ck["milestones"][0]["by_target_pct"]


def test_held_removal_shows_up_as_a_cost(make_deck, index):
    deck = make_deck(["1 Blue Commander", "36 Island", "20 Swords to Plowshares", "43 Bear"], commander=["Blue Commander"])
    s = settings(milestones=[FOUR_BY_4], iterations=2000, seed=5)
    ck = run_check(deck, s, index, workers=1)["check"]
    rexp = next(e for e in ck["experiments"] if e["id"] == "removal_for_rocks")
    assert rexp["milestones"][0]["on_track"]["diff"] > 0  # rocks instead of held cards: more mana sooner
    finding = next(f for f in ck["findings"] if f["area"] == "interaction")
    assert "goldfish cannot value interaction" in finding["detail"]
    removal = next(r for r in ck["roles"] if r["role"] == "removal")
    assert removal["avg_in_hand"] > 0


def test_no_targets_means_no_experiments_and_says_so(make_deck, index):
    deck = make_deck(["1 Blue Commander", "40 Island", "59 Bear"], commander=["Blue Commander"])
    s = settings(milestones=[Milestone("four", "Four mana", "mana_available", amount=4)], iterations=300)
    ck = run_check(deck, s, index, workers=1)["check"]
    assert ck["verdict"]["status"] == "no_targets"
    assert ck["experiments"] == [] and ck["skipped_experiments"]
    assert ck["findings"][0]["title"] == "No target turns set"
    lands = next(f for f in ck["findings"] if f["area"] == "lands")
    assert "not tested" in lands["detail"]


def test_verdict_wording():
    rows = [
        {"label": "A", "target_turn": 4, "on_track": True, "by_target_pct": 80.0, "gap_pp": 5.0, "turn_at_bar": 4},
        {"label": "B", "target_turn": 6, "on_track": False, "by_target_pct": 60.0, "gap_pp": -15.0, "turn_at_bar": None},
    ]
    v = verdict(rows, 75)
    assert v["status"] == "off_track" and v["on_track"] == 1 and v["targeted"] == 2
    assert "within the horizon" in v["headline"]
    assert verdict(rows[:1], 75)["status"] == "on_track"


def test_bracket_moves_the_bar_not_the_games(make_deck):
    deck = make_deck(["1 Blue Commander", "36 Island", "63 Bear"], commander=["Blue Commander"])
    s = settings(milestones=[FOUR_BY_4], iterations=2000, seed=3)
    s.validate()
    base = engine.run([engine.prepare(deck, s)], s, s.seed, s.iterations, 1)[0]
    rows = {}
    for b in (None, 1, 2, 3, 4, 5):
        s.bracket = b
        rows[b] = milestone_status(base, s)[0]
    pct = rows[None]["by_target_pct"]
    assert 50 < pct < 95, pct  # the deck sits between the loosest and strictest bars
    for b, row in rows.items():
        bar = DEFAULT_ON_TRACK_PCT if b is None else BRACKET_ON_TRACK_PCT[b]
        assert row["by_target_pct"] == pct  # same games whatever the bracket
        assert row["on_track"] == (pct >= bar) and row["gap_pp"] == round(pct - bar, 1)
    assert rows[1]["on_track"] and not rows[5]["on_track"]


def test_stall_codes_cover_every_turn(make_deck, index):
    deck = make_deck(["1 Blue Commander", "38 Island", "61 Bear"], commander=["Blue Commander"])
    s = settings(milestones=[FOUR_BY_4], iterations=200)
    report = run_check(deck, s, index, workers=1, experiments=False)
    rows = report["check"]["turns"]["by_turn_pct"]
    for t in range(s.horizon):
        assert abs(sum(r[t] for r in rows.values()) - 100) < 0.5
    assert set(rows) == {"something cast", *engine.STALL_LABELS.values()}
