"""The goal question and its advice (goldfish.advice): the bracket each goal
aims for, the cuts the bracket rules require, the cut list played over the
same shuffles, consistency judged by the milestones, and power judged by how
soon the deck wins, with the options the bracket still allows."""

import pytest

from conftest import CARDS, EM, rec, settings
from goldfish import brackets
from goldfish.advice import check_and_advise, render_advice_text, target_bracket
from goldfish.advice.lower import required_cuts
from goldfish.advice.power import faster_experiments
from goldfish.advice.room import game_changers_in_colours, one_card_away
from goldfish.advice.run import advise
from goldfish.check import run_check_parts
from goldfish.cli.parser import build_parser
from goldfish.config import Milestone, Settings, load_config, parse_goal
from goldfish.data import spellbook
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck
from goldfish.server.builders import settings_from
from goldfish.server.schemas import SettingsIn


def _gc(name, type_line="Artifact", rank=None):
    r = rec(name, type_line, "{2}", "", 2, pt=(1, 1) if "Creature" in type_line else None)
    r["game_changer"] = True
    if rank is not None:
        r["edhrec_rank"] = rank
    return r


EXTRA = [
    _gc("Changer One", rank=30), _gc("Changer Two", rank=10), _gc("Changer Three", rank=20), _gc("Changer Four"),
    _gc("Boss Changer", f"Legendary Creature {EM} Golem"),
    rec("Land Wipe", "Sorcery", "{2}", "Destroy all lands.", 2),
    rec("Blank Sorcery", "Sorcery", "{5}", "", 5),
    rec("Big Hitter", f"Creature {EM} Giant", "{5}", "", 5, pt=(12, 12)),
]


def _combo(vid, cards, produces=("Infinite colorless mana", "Win the game"), mana="{2}{U}"):
    return {
        "id": vid,
        "uses": [{"card": {"name": n, "oracleId": f"oid-{n}"}, "zoneLocations": z, "quantity": 1, "mustBeCommander": False,
                  "battlefieldCardState": "", "exileCardState": ""} for n, z in zip(cards, ("B", "H"))],
        "requires": [], "status": "OK", "legalities": {"commander": True}, "manaNeeded": mana, "bracketTag": "R",
        "produces": [{"feature": {"name": p}} for p in produces], "popularity": 5, "easyPrerequisites": "", "notablePrerequisites": "",
    }


COMBOS = spellbook.ComboIndex(spellbook.two_card_records({"timestamp": "2026-12-01T00:00:00Z",
                                                          "variants": [_combo("1-2", ["Sol Ring", "Divination"])]}))
FOUR = Milestone("four", "Four mana", "mana_available", amount=4, target_turn=4)


@pytest.fixture(scope="module")
def big_index():
    return CardIndex(CARDS + EXTRA)


def _deck(index, lines, commander="Blue Commander", lands="38 Island"):
    filler = 99 - sum(int(x.split()[0]) for x in [lands, *lines])
    text = "\n".join(["Commander", f"1 {commander}", "Deck", lands, *lines, f"{filler} Bear"])
    return build_deck(text, index, name="t", commander_names=[commander])


# ---------------------------------------------------------------------------
# The question
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("goal, aim, stated, est, want", [
    ("lower", None, None, 4, 3),  # one below where it plays
    ("lower", None, 2, 4, 2),  # the bracket picked, when it plays above it
    ("lower", None, 4, 3, 2),  # picked higher than it plays: still one below
    ("lower", None, None, 1, 1),  # bracket 1 stays 1
    ("lower", 1, 3, 4, 1),  # the bracket aimed for wins
    ("consistency", None, 2, 3, 2),  # stays in the bracket picked
    ("consistency", None, None, 3, 3),  # not sure: the estimate
    ("power", None, 2, 3, 2),
    ("power", None, None, 3, 3),
    ("power", 4, 3, 3, 4),  # power may go up to a higher bracket
    ("assess", 2, 3, 4, 4),  # assess always reads the estimate
])
def test_target_bracket(goal, aim, stated, est, want):
    assert target_bracket(goal, aim, stated, est)[0] == want


def test_goal_from_config_command_line_and_request(tmp_path):
    assert parse_goal(None) == "assess" and parse_goal("Lower") == "lower"
    assert parse_goal("consistency") == "consistency" and parse_goal("consistent") == "consistency" and parse_goal("Power") == "power"
    with pytest.raises(ValueError):
        parse_goal("faster")
    with pytest.raises(ValueError, match="now two goals: consistency .* or power"):
        parse_goal("raise")
    cfg = tmp_path / "deck.yaml"
    cfg.write_text("goal: lower\ngoal_bracket: 2\n", encoding="utf-8")
    s = load_config(cfg)
    assert s.goal == "lower" and s.goal_bracket == 2
    args = build_parser().parse_args(["check", "deck.txt", "--goal", "power", "--aim-bracket", "3"])
    assert args.goal == "power" and args.aim_bracket == 3
    bad = Settings(goal="faster")
    with pytest.raises(ValueError, match="goal"):
        bad.validate()


def test_request_settings_carry_the_goal(index):
    deck = _deck(index, [])
    s = settings_from(SettingsIn(goal="lower", goal_bracket=2), deck)
    assert s.goal == "lower" and s.goal_bracket == 2
    assert settings_from(SettingsIn(), deck).goal == "assess"


# ---------------------------------------------------------------------------
# Lowering: the cuts the rules require
# ---------------------------------------------------------------------------

def _by_name(deck, preferred=()):
    order = list(preferred)
    return lambda cid: (order.index(deck.cards[cid].name) if deck.cards[cid].name in order else len(order), deck.cards[cid].name)


def test_bracket_3_keeps_three_game_changers_and_cuts_the_one_ranked_first(big_index):
    deck = _deck(big_index, ["1 Changer One", "1 Changer Two", "1 Changer Three", "1 Changer Four"])
    b = brackets.content(deck, [])
    cuts, blockers, rules = required_cuts(deck, b, [], 3, _by_name(deck, ["Changer Three"]))
    assert [deck.cards[c.cid].name for c in cuts] == ["Changer Three"] and not blockers
    assert rules[0]["area"] == "game_changers" and "allows up to 3" in rules[0]["text"]


def test_lower_rules_cut_land_denial_extra_turns_and_combo_pieces(big_index, index):
    deck = _deck(big_index, ["1 Changer One", "1 Land Wipe", "1 Sol Ring", "1 Divination"])
    found = COMBOS.find(deck)
    b = brackets.content(deck, found)
    cuts, blockers, _ = required_cuts(deck, b, found, 2, _by_name(deck, ["Divination"]))
    names = {deck.cards[c.cid].name for c in cuts}
    assert names == {"Changer One", "Land Wipe", "Divination"} and not blockers  # one piece of the combo, the one ranked first
    cuts3, _, _ = required_cuts(deck, b, found, 3, _by_name(deck))
    assert {deck.cards[c.cid].name for c in cuts3} == {"Land Wipe"}  # bracket 3 allows the Game Changer and the combo


def test_a_commander_that_breaks_the_rules_is_reported_not_cut(big_index):
    deck = _deck(big_index, ["1 Changer One"], commander="Boss Changer", lands="38 Wastes")
    b = brackets.content(deck, [])
    cuts, blockers, _ = required_cuts(deck, b, [], 2, _by_name(deck))
    assert [deck.cards[c.cid].name for c in cuts] == ["Changer One"]
    assert blockers and "commander" in blockers[0] and "Boss Changer" in blockers[0]


def test_lowering_plays_the_cut_list_and_measures_the_new_bracket(big_index):
    deck = _deck(big_index, ["1 Changer One", "1 Sol Ring", "1 Divination"])
    s = settings(milestones=[FOUR], iterations=600, seed=21, goal="lower", goal_bracket=2)
    s.validate()
    report = check_and_advise(deck, s, big_index, workers=1, combos=COMBOS)
    a = report["advice"]
    assert a["goal"] == "lower" and a["target_bracket"] == 2 and a["target_reason"] == "the bracket you aimed for"
    assert report["check"]["bracket"]["estimate"] >= 3
    plan = a["plan"]
    cut = {c["card"] for c in plan["cuts"]}
    assert "Changer One" in cut and len(cut & {"Sol Ring", "Divination"}) == 1
    assert all(c["rule"] for c in plan["cuts"] if c["card"] in ("Changer One", "Sol Ring", "Divination"))
    assert plan["estimate"] <= 2 and plan["meets_target"] and plan["games"] == 600
    exps = report["check"]["experiments"]
    assert exps and all(any(m["key"] == "win_turn" for m in e["deck"]) for e in exps)  # what power reads
    assert a["swaps"] and all("measures" in r for r in a["swaps"])
    assert {r["kind"] for r in a["recommendations"]} >= {"cut", "result"}
    text = render_advice_text(a)
    assert "Lower its power level" in text and "Cut for bracket 2's rules" in text and "Seed 21" in text


def test_lowering_a_deck_already_at_the_target_says_so(big_index):
    deck = _deck(big_index, [])
    s = settings(milestones=[FOUR], iterations=300, seed=5, goal="lower", goal_bracket=2)
    s.validate()
    a = check_and_advise(deck, s, big_index, workers=1, experiments=False)["advice"]
    assert a["plan"] is None and not a["swaps"]
    assert a["recommendations"][0]["title"].startswith("It already plays like bracket 1")


# ---------------------------------------------------------------------------
# Consistency and power
# ---------------------------------------------------------------------------

def test_game_changers_in_colours_most_played_first(big_index):
    deck = _deck(big_index, ["1 Changer One"])
    names = game_changers_in_colours(deck, big_index)
    assert names[:2] == ["Changer Two", "Changer Three"]  # by EDHREC rank; Changer One is in the list already
    assert "Changer One" not in names and "Changer Four" in names


def test_combos_one_card_away(big_index):
    away = one_card_away(_deck(big_index, ["1 Sol Ring"]), big_index, COMBOS)
    assert [(r["add"], r["with"]) for r in away] == [("Divination", "Sol Ring")]
    assert not one_card_away(_deck(big_index, ["1 Sol Ring", "1 Divination"]), big_index, COMBOS)  # complete already
    red = _deck(big_index, ["1 Sol Ring"], commander="Colourless Boss", lands="38 Wastes")
    assert not one_card_away(red, big_index, COMBOS)  # Divination is outside a colourless deck's identity


def _idle_run(index, goal, aim=None, more=(), seed=8):
    deck = _deck(index, ["1 Blank Sorcery", "1 Big Hitter", *more])
    s = settings(milestones=[FOUR], iterations=1500, seed=seed, goal=goal, goal_bracket=aim)
    s.validate()
    run = run_check_parts(deck, s, index, workers=1, experiments=False)
    return run, advise(run, deck, index, COMBOS, workers=1, measured=True)


def test_consistency_tries_rocks_and_card_draw_for_the_cards_that_do_nothing(big_index):
    run, a = _idle_run(big_index, "consistency")
    rows = {r["card"]: r for r in a["swaps"]}
    assert rows["Blank Sorcery"]["dead_weight"]  # cut for a blank card of the same cost: nothing changes
    assert not rows["Big Hitter"]["dead_weight"]  # a 12/12 speeds the kill clock
    assert [p["style"] for p in a["packages"]] == ["rock", "draw"]
    assert all("Blank Sorcery" in p["cards"] and "Big Hitter" not in p["cards"] for p in a["packages"])
    idle = next(r for r in a["recommendations"] if r["title"] == "Cards that do nothing measurable for your plan")
    assert "Blank Sorcery" in idle["cards"] and "plain 2 mana rocks" in idle["detail"] and "plain draw twos" in idle["detail"]
    assert "game_changers" not in a and "one_card_away" not in a  # power's lists, not consistency's
    assert a["target_bracket"] == run.report["check"]["bracket"]["estimate"]
    assert "Make it more consistent" in render_advice_text(a)


def test_power_judges_by_win_speed_and_lists_what_the_bracket_allows(big_index):
    run, a = _idle_run(big_index, "power", aim=3, more=["1 Sol Ring"])
    assert run.report["check"]["bracket"]["estimate"] < 3 and a["target_bracket"] == 3
    rows = {r["card"]: r for r in a["swaps"]}
    assert rows["Blank Sorcery"]["dead_weight"] and not rows["Big Hitter"]["dead_weight"]
    assert rows["Big Hitter"]["measures"]["win_turn"]["effect"] < 0  # without it the deck wins later
    assert [p["style"] for p in a["packages"]] == ["rock"]
    assert a["game_changers"] == {"limit": 3, "have": 0, "room": 3, "options": a["game_changers"]["options"]}
    assert a["game_changers"]["options"][:2] == ["Changer Two", "Changer Three"] and a["combos_checked"]
    titles = [r["title"] for r in a["recommendations"]]
    assert "Room for 3 more Game Changers in bracket 3" in titles
    combo = next(r for r in a["recommendations"] if r["title"] == "Two-card combos one card away")
    assert combo["cards"] == ["Divination"] and combo["basis"] == "not simulated"
    text = render_advice_text(a)
    assert "Raise its power level" in text and "Up to bracket 3" in text


def _exp(eid, diff, significant=True, on_track_diff=0.0):
    wt = {"key": "win_turn", "metric": "average winning turn (no win counts as T13)", "a": 9.0, "b": 9.0 + diff, "diff": diff,
          "ci95": 0.05, "digits": 2, "unit": "turns", "significant": significant}
    ot = {"metric": "reached by T4", "a": 60.0, "b": 60.0 + on_track_diff, "diff": on_track_diff, "ci95": 1.0, "unit": "%",
          "significant": on_track_diff != 0, "meaningful": abs(on_track_diff) >= 2}
    return {"id": eid, "title": eid, "description": "cut a card; add a card", "games": 1000, "deck": [wt],
            "milestones": [{"id": "four", "label": "Four mana", "target_turn": 4, "on_track": ot}]}


def test_power_suggests_check_experiments_that_win_sooner_inside_the_land_range():
    ck = {"experiments": [_exp("lands_+1", -0.3), _exp("lands_+2", -0.5), _exp("removal_for_rocks", -0.8),
                          _exp("more_draw", -0.05), _exp("colour_swap", -0.2, significant=False), _exp("tutor_for_rocks", -0.4, on_track_diff=-5)]}
    rows, outside = faster_experiments(ck, 37, (36, 38))
    assert [r["id"] for r in rows] == ["tutor_for_rocks", "lands_+1"]  # the most sooner first; interaction swaps left out
    assert rows[0]["worse"] and not rows[1]["worse"]  # a trade-off is kept, and marked
    assert outside == ["lands_+2 (39 lands)"]
    rows, outside = faster_experiments(ck, 37, None)
    assert [r["id"] for r in rows] == ["lands_+2", "tutor_for_rocks", "lands_+1"] and not outside


def test_assess_points_to_the_findings_and_the_bracket(big_index):
    deck = _deck(big_index, ["1 Changer One"])
    s = settings(milestones=[FOUR], iterations=300, seed=3, bracket=2)
    s.validate()
    a = check_and_advise(deck, s, big_index, workers=1, experiments=False)["advice"]
    assert a["goal"] == "assess" and a["scorecard"]["bracket"]["estimate"] == 3
    assert a["recommendations"][0]["title"] == "Plays above bracket 2" and "Changer One" in a["recommendations"][0]["cards"]
    assert a["scorecard"]["lines"][0] == "Plays like at least bracket 3 (Upgraded)."
