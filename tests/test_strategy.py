"""Strategy settings: target turns as a range, milestones as steps or wins,
"at least N of these on the battlefield", and the land count the player wants."""

from types import SimpleNamespace

import numpy as np
import pytest

from conftest import settings
from goldfish import brackets, engine
from goldfish.check import milestone_status, verdict
from goldfish.check.findings import _best_effect, _land_finding
from goldfish.cli import build_parser
from goldfish.cli.loading import apply_land_range, apply_targets
from goldfish.config import Milestone, Settings, load_config, milestone_from_dict
from goldfish.config.milestones import parse_target
from goldfish.config.whole_range import format_whole_range, parse_whole_range
from goldfish.engine.prepared import prepare

# ----- whole numbers and ranges -----


@pytest.mark.parametrize("value, expected", [
    (None, None), ("", None), (5, (5, 5)), (5.0, (5, 5)), ("5", (5, 5)), (" 4-6 ", (4, 6)), ("4 - 6", (4, 6)),
    ("4 to 6", (4, 6)), ("6-6", (6, 6)), ([36, 38], (36, 38)), ((37, 37), (37, 37)),
])
def test_whole_ranges_are_read(value, expected):
    assert parse_whole_range(value, "x") == expected


@pytest.mark.parametrize("value", ["4.5", 4.5, True, "abc", "4-", "-4", "4-6-8", [36.5, 38], ["36", 38], [1, 2, 3]])
def test_anything_but_whole_numbers_is_refused(value):
    with pytest.raises(ValueError, match="whole number"):
        parse_whole_range(value, "x")


def test_a_backwards_range_is_refused():
    with pytest.raises(ValueError, match="lower number to the higher"):
        parse_whole_range("6-4", "x")


def test_ranges_are_written_back_as_typed():
    assert format_whole_range(37, 37) == "37" and format_whole_range(36, 38) == "36-38"


@pytest.mark.parametrize("value, expected", [(None, (None, None)), (5, (None, 5)), ("4-6", (4, 6)), ("6-6", (None, 6))])
def test_target_turns(value, expected):
    assert parse_target(value) == expected


# ----- milestones -----


def test_a_target_range_from_config():
    m = milestone_from_dict({"id": "cmd", "label": "Commander", "type": "cast", "cards": ["Blue Commander"], "target_turn": "4-6"})
    assert (m.target_from, m.target_turn, m.target_text) == (4, 6, "T4 to T6")
    assert m.as_dict()["target_from"] == 4
    one = milestone_from_dict({"id": "cmd", "label": "Commander", "type": "cast", "cards": ["Blue Commander"], "target_turn": 5})
    assert (one.target_from, one.target_turn, one.target_text) == (None, 5, "T5")
    with pytest.raises(ValueError, match="cmd"):
        milestone_from_dict({"id": "cmd", "label": "Commander", "type": "cast", "cards": ["Blue Commander"], "target_turn": "4.5"})


@pytest.mark.parametrize("milestone, message", [
    (Milestone("m", "m", "cast", cards=["Bear"], target_from=6, target_turn=6), "target range"),
    (Milestone("m", "m", "cast", cards=["Bear"], target_from=0, target_turn=6), "target range"),
    (Milestone("m", "m", "some_on_battlefield", cards=["Bear", "Sol Ring"], count=3), "count"),
    (Milestone("m", "m", "some_on_battlefield", cards=["Bear", "Sol Ring"], count=0), "count"),
    (Milestone("m", "m", "some_on_battlefield", cards=[], count=1), "cards"),
])
def test_settings_refuse_bad_milestones(milestone, message):
    with pytest.raises(ValueError, match=message):
        Settings(milestones=[milestone]).validate()


def test_some_on_battlefield_sits_between_any_and_all(make_deck):
    deck = make_deck(["1 Blue Commander", "38 Island", "6 Sol Ring", "6 Arcane Signet", "49 Bear"], commander=["Blue Commander"])
    cards = ["Sol Ring", "Arcane Signet", "Bear"]
    s = settings(iterations=400, milestones=[
        Milestone("any", "any", "any_on_battlefield", cards=cards),
        Milestone("some", "some", "some_on_battlefield", cards=cards, count=2),
        Milestone("all", "all", "all_on_battlefield", cards=cards),
    ])
    s.validate()
    res = engine.run([prepare(deck, s)], s, s.seed, s.iterations, 1)[0]
    turns = np.where(res["milestones"] == 0, 999, res["milestones"])  # 0 is never
    assert (turns[:, 0] <= turns[:, 1]).all() and (turns[:, 1] <= turns[:, 2]).all()
    assert (turns[:, 0] < turns[:, 1]).any() and (turns[:, 1] < turns[:, 2]).any()
    assert Milestone("some", "some", "some_on_battlefield", cards=cards, count=2).describe().startswith("at least 2 of these")


def test_a_target_range_is_judged_at_its_last_turn(make_deck):
    deck = make_deck(["1 Blue Commander", "40 Island", "59 Bear"], commander=["Blue Commander"])
    s = settings(iterations=300, bracket=3, milestones=[Milestone("four", "Four mana", "mana_available", amount=4, target_from=3, target_turn=5)])
    res = engine.run([prepare(deck, s)], s, s.seed, s.iterations, 1)[0]
    row = milestone_status(res, s)[0]
    assert row["target_text"] == "T3 to T5"
    assert row["by_target_pct"] == row["by_turn_pct"][4] and row["by_from_pct"] == row["by_turn_pct"][2]
    off = dict(row, on_track=False, gap_pp=-10.0, turn_at_bar=None)
    assert "(target T3 to T5)" in verdict([off], 75)["headline"]


# ----- command line and config -----


def test_command_line_targets_and_lands():
    s = Settings(milestones=[Milestone("cmd", "Commander", "cast", cards=["Bear"], target_turn=4)])
    apply_targets(s, ["cmd=4-6"])
    assert (s.milestones[0].target_from, s.milestones[0].target_turn) == (4, 6)
    apply_targets(s, ["cmd=5"])
    assert (s.milestones[0].target_from, s.milestones[0].target_turn) == (None, 5)
    with pytest.raises(ValueError, match="MILESTONE=FROM-TO"):
        apply_targets(s, ["cmd=4.5"])
    args = build_parser().parse_args(["check", "deck.txt", "--lands", "36-38"])
    apply_land_range(s, args.lands)
    assert s.land_range == (36, 38) and s.land_range_text == "36-38"
    with pytest.raises(ValueError, match="--lands"):
        apply_land_range(s, "36.5")


def test_land_count_in_config(tmp_path):
    p = tmp_path / "deck.yaml"
    p.write_text("land_count: 36-38\n", encoding="utf-8")
    assert load_config(p).land_range == (36, 38)
    p.write_text("land_count: 37\n", encoding="utf-8")
    assert load_config(p).land_range == (37, 37)
    with pytest.raises(ValueError, match="whole number from 1 to 99|1 to 99"):
        Settings(land_range=(0, 38)).validate()


# ----- the commander alone reaching a win milestone -----


@pytest.mark.parametrize("milestone, flagged", [
    (Milestone("w", "Board", "any_on_battlefield", cards=["Ulalek", "Roaming Throne"], win=True), True),
    (Milestone("w", "Board", "any_on_battlefield", cards=["Ulalek", "Roaming Throne"]), False),  # a step
    (Milestone("w", "Board", "some_on_battlefield", cards=["Ulalek", "Roaming Throne"], count=2, win=True), False),
    (Milestone("w", "Board", "some_on_battlefield", cards=["Ulalek", "Roaming Throne"], count=1, win=True), True),
    (Milestone("w", "Board", "all_on_battlefield", cards=["Ulalek", "Roaming Throne"], win=True), False),
    (Milestone("w", "Board", "all_on_battlefield", cards=["Ulalek"], win=True), True),
    (Milestone("w", "Cast", "cast", cards=["ulalek"], win=True), True),
])
def test_commander_alone_win_is_flagged(milestone, flagged):
    notes = brackets.commander_alone_notes([milestone], ["Ulalek"])
    assert bool(notes) == flagged
    if flagged:
        assert "step in the strategy" in notes[0]


# ----- land advice and the land count the player wants -----


def _land_ctx(lands: int, land_range, plus: float, minus: float, on_track: bool = True):
    """A deck check context with only what the land finding reads. plus and
    minus are the change in on-track points from two lands more or fewer."""
    games = 20
    status = [{"id": "m", "label": "Six mana", "target_turn": 6, "on_track": on_track}]

    def exp(step: int, diff: float) -> dict:
        m = {"a": 85.0, "b": 85.0 + diff, "diff": diff, "meaningful": abs(diff) >= 2}
        return {"id": f"lands_{step:+d}", "title": f"{step:+d} lands", "description": "a test swap",
                "milestones": [{"id": "m", "label": "Six mana", "target_turn": 6, "on_track": m}]}

    exps = [exp(1, plus / 2), exp(2, plus), exp(-1, minus / 2), exp(-2, minus)]
    ctx = SimpleNamespace(
        stats={"lands": lands, "mdfc_lands": 0}, focus=6, bar=75.0, ms_status=status, by_id={e["id"]: e for e in exps},
        settings=Settings(land_range=land_range),
        res={"drop": np.ones((games, 6), bool), "lands": np.full((games, 6), 4.0), "screwed": np.zeros(games, bool),
             "flooded": np.zeros(games, bool), "mulligans": np.zeros(games, int)},
    )
    ctx.best = lambda e, sign, only_off_track=False: _best_effect(e, status, only_off_track, sign)
    return ctx


def test_without_a_range_more_lands_is_a_trade_off():
    f = _land_finding(_land_ctx(38, None, plus=3.0, minus=-3.0))
    assert f["severity"] == "info" and "trade-off" in f["detail"]


def test_a_range_stops_advice_past_it_when_everything_is_on_track():
    f = _land_finding(_land_ctx(38, (36, 38), plus=3.0, minus=-3.0))
    assert f["severity"] == "ok" and "inside the 36-38 you want" in f["detail"]
    assert any("outside the 36-38 lands you want, so not suggested" in e for e in f["evidence"])
    assert "the land count you want: 36-38 (modal double faced lands not counted)" in f["evidence"]


def test_advice_inside_the_range_is_still_given():
    f = _land_finding(_land_ctx(36, (36, 38), plus=3.0, minus=-3.0))
    assert f["severity"] == "info" and "+2 lands" in f["detail"]


def test_an_off_track_milestone_is_reported_even_past_the_range():
    f = _land_finding(_land_ctx(38, (36, 38), plus=12.0, minus=-3.0, on_track=False))
    assert f["severity"] == "problem" and "only past the 36-38 you want" in f["title"]
    assert "That makes 40 lands" in f["detail"] and "more ramp or cheaper cards" in f["detail"]


def test_a_list_outside_the_range_is_pointed_out():
    f = _land_finding(_land_ctx(34, (36, 38), plus=1.0, minus=-1.0))
    assert f["severity"] == "warning" and f["title"] == "Land count is outside the 36-38 you want"
    assert "34 lands, fewer than" in f["detail"]
