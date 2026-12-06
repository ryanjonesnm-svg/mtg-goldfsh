"""The bracket estimate: card text checks, Game Changers, Commander Spellbook
combos (infinite by result name), their states and prerequisites, combo
milestones in the engine, the early infinite combo rule, and the speed
measure with the kill clock. No network."""

import gzip
import json
from types import SimpleNamespace

import numpy as np
import pytest

from conftest import CARDS, rec, settings
from goldfish import brackets, engine
from goldfish.check import render_check_text, run_check
from goldfish.combos import combo_detail, combo_milestones, read_prerequisites, read_state
from goldfish.config import BRACKET_ON_TRACK_PCT, Milestone
from goldfish.config.combo import ComboDetail, ComboPiece, Requirement
from goldfish.data import spellbook
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck


def card(text: str):
    return SimpleNamespace(full_text=text, oracle=text)


# ---------------------------------------------------------------------------
# Card text: mass land denial and extra turns
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name, text", [
    ("Armageddon", "Destroy all lands."),
    ("Ruination", "Destroy all nonbasic lands."),
    ("Jokulhaups", "Destroy all artifacts, creatures, and lands. They can't be regenerated."),
    ("Sunder", "Return all lands to their owners' hands."),
    ("Winter Orb", "As long as this artifact is untapped, players can't untap more than one land during their untap steps."),
    ("Static Orb", "As long as this artifact is untapped, players can't untap more than two permanents during their untap steps."),
    ("Back to Basics", "Nonbasic lands don't untap during their controllers' untap steps."),
    ("Blood Moon", "Nonbasic lands are Mountains."),
    ("Tectonic Break", "Each player sacrifices X lands of their choice."),
    ("Death Cloud", "Each player loses X life, discards X cards, sacrifices X creatures of their choice, then sacrifices X lands of their choice."),
    ("four lands", "Each player sacrifices four lands of their choice."),
])
def test_mass_land_denial_is_found(name, text):
    assert brackets.mass_land_denial(card(text)), name


@pytest.mark.parametrize("name, text", [
    ("a wrath", "Destroy all creatures. They can't be regenerated."),
    ("one land", "Destroy target land."),
    ("spares lands", "Destroy all other permanents except for lands and tokens."),
    ("one player's lands", "-7: Destroy all lands target player controls."),
    ("your own lands", "Return all lands you control to their owner's hand."),
    ("two lands each", "Each player sacrifices two lands of their choice."),
    ("reminder text only", "Flash (Destroy all lands is not this card's text.)"),
])
def test_mass_land_denial_leaves_these_alone(name, text):
    assert brackets.mass_land_denial(card(text)) is None, name


def test_extra_turns_by_text():
    assert brackets.extra_turns(card("Target player takes an extra turn after this one."))
    assert brackets.extra_turns(card("Take an extra turn after this one. Exile this spell."))
    assert not brackets.extra_turns(card("Draw a card."))
    assert not brackets.extra_turns(card("Flash (This is not about taking an extra turn after this one.)"))


# ---------------------------------------------------------------------------
# The list: Game Changers and the content floor
# ---------------------------------------------------------------------------

def _gc(name):
    r = rec(name, "Artifact", "{2}", "", 2)
    r["game_changer"] = True
    return r


EXTRA = [
    _gc("Changer One"), _gc("Changer Two"), _gc("Changer Three"), _gc("Changer Four"),
    rec("Land Wipe", "Sorcery", "{2}", "Destroy all lands.", 2),
    rec("Time Spell", "Sorcery", "{2}", "Take an extra turn after this one.", 2),
]


@pytest.fixture(scope="module")
def big_index():
    return CardIndex(CARDS + EXTRA)


def _deck(index, extra_lines, lands="40 Wastes", commander="Colourless Boss"):
    lines = ["Commander", f"1 {commander}", "Deck", lands, *extra_lines]
    filler = 99 - sum(int(x.split()[0]) for x in [lands, *extra_lines])
    lines.append(f"{filler} Bear")
    return build_deck("\n".join(lines), index, name="t", commander_names=[commander])


@pytest.mark.parametrize("extra, floor, area", [
    ([], 1, None),
    (["1 Time Spell"], 2, "extra_turns"),
    (["1 Changer One"], 3, "game_changers"),
    (["1 Changer One", "1 Changer Two", "1 Changer Three"], 3, "game_changers"),
    (["1 Changer One", "1 Changer Two", "1 Changer Three", "1 Changer Four"], 4, "game_changers"),
    (["1 Land Wipe"], 4, "mass_land_denial"),
])
def test_content_floor(big_index, extra, floor, area):
    c = brackets.content(_deck(big_index, extra), None)
    assert c["floor"] == floor
    if area:
        top = max(c["reasons"], key=lambda r: r["bracket"])
        assert top["area"] == area and top["cards"]
    else:
        assert c["reasons"] == []


def test_game_changers_come_from_scryfall_flag(big_index):
    c = brackets.content(_deck(big_index, ["1 Changer Two", "1 Sol Ring"]), None)
    assert c["game_changers"] == ["Changer Two"]  # Sol Ring is not flagged in this index


# ---------------------------------------------------------------------------
# Commander Spellbook data
# ---------------------------------------------------------------------------

def variant(vid, cards, zones=None, produces=("Infinite colorless mana",), tag="R", status="OK", requires=(), legal=True,
            qty=1, mbc=None, mana="", pop=0, states=None, easy="", notable=""):
    zones = zones or ["B"] * len(cards)
    mbc = mbc or [False] * len(cards)
    states = states or [""] * len(cards)
    return {
        "id": vid,
        "uses": [{"card": {"name": n, "oracleId": f"oid-{n}"}, "zoneLocations": list(z), "quantity": qty, "mustBeCommander": m,
                  "battlefieldCardState": s, "exileCardState": ""}
                 for n, z, m, s in zip(cards, zones, mbc, states)],
        "requires": list(requires),
        "status": status,
        "legalities": {"commander": legal},
        "manaNeeded": mana,
        "bracketTag": tag,
        "produces": [{"feature": {"name": p}} for p in produces],
        "popularity": pop,
        "easyPrerequisites": easy,
        "notablePrerequisites": notable,
    }


PAYLOAD = {
    "timestamp": "2026-12-01T00:00:00Z",
    "variants": [
        variant("1-2", ["Sol Ring", "Divination"], zones=("B", "H"), produces=("Infinite colorless mana", "Win the game"),
                mana="{2}{U}", pop=5),
        variant("3-4", ["Bear", "Sol Ring"], tag="C", pop=50, states=("without summoning sickness", "")),
        variant("5-6", ["Bear", "Brainstorm"], produces=("Draw a card",), tag="E"),
        variant("7-8", ["Blue Commander", "Brainstorm"], zones=("C", "H"), mbc=(True, False), tag="S",
                produces=("Target opponent loses the game",)),
        variant("9-10", ["Lotus Petal", "Grizzly Bears"], produces=("Mass land denial", "Infinite colored mana")),
        variant("x1", ["Sol Ring", "Bear", "Island"]),  # three cards
        variant("x2", ["Sol Ring", "Bear"], requires=[{"template": "a creature"}]),
        variant("x3", ["Sol Ring", "Bear"], status="NW"),
        variant("x4", ["Sol Ring", "Bear"], legal=False),
        variant("x5", ["Sol Ring", "Bear"], qty=2),
    ],
}


def _index():
    return spellbook.ComboIndex(spellbook.two_card_records(PAYLOAD))


def _combo(vid):
    return next(c for c in _index().combos if c.id == vid)


def test_only_checked_two_card_combos_are_kept():
    ids = [r["id"] for r in spellbook.two_card_records(PAYLOAD)]
    assert ids == ["1-2", "3-4", "5-6", "7-8", "9-10"]


@pytest.mark.parametrize("results, infinite, win, mld", [
    (["Infinite colorless mana"], True, None, []),
    (["Near-infinite ETB"], True, None, []),
    (["Infinitely large creatures"], True, None, []),
    (["Draw a card", "Mill a card"], False, None, []),
    (["Win the game"], False, "all", []),
    (["Infinite damage to each opponent"], True, "all", []),
    (["Infinite lifeloss for all players"], True, "all", []),
    (["Infinite turns"], True, "all", []),
    (["Target opponent loses the game"], False, "one", []),
    (["Infinite lifegain"], True, None, []),
    (["Mass land denial"], False, None, ["Mass land denial"]),
])
def test_results_are_classified_by_name(results, infinite, win, mld):
    assert spellbook.classify_results(results) == {"infinite": infinite, "win": win, "mld": mld}


def test_find_puts_wins_first_then_infinite_and_honours_must_be_commander(make_deck):
    idx = _index()
    deck = make_deck(["1 Blue Commander", "40 Island", "1 Sol Ring", "1 Divination", "1 Brainstorm", "55 Bear"], commander=["Blue Commander"])
    # infinite win, then a win that is not infinite, then infinite, then the rest
    assert [c.id for c in idx.find(deck)] == ["1-2", "7-8", "3-4", "5-6"]
    not_commander = make_deck(["1 Azorius Boss", "1 Blue Commander", "40 Island", "1 Brainstorm", "56 Bear"], commander=["Azorius Boss"])
    assert "7-8" not in [c.id for c in idx.find(not_commander)]


def test_load_combos_from_the_cache_and_offline(tmp_path):
    with pytest.raises(FileNotFoundError, match="offline"):
        spellbook.load_combos(tmp_path, refresh=False)
    with gzip.open(tmp_path / spellbook.RAW_NAME, "wt", encoding="utf-8") as fh:
        json.dump(PAYLOAD, fh)
    idx = spellbook.load_combos(tmp_path, refresh=False)
    assert len(idx) == 5 and idx.timestamp == PAYLOAD["timestamp"]
    assert (tmp_path / spellbook.INDEX_NAME).exists()
    assert len(spellbook.load_combos(tmp_path, refresh=False)) == 5  # from the built index


# ---------------------------------------------------------------------------
# Card states and prerequisites
# ---------------------------------------------------------------------------

PIECES = ["Selvala, Heart of the Wilds", "Umbral Mantle"]


@pytest.mark.parametrize("sentence, kind, extra", [
    ("Selvala does not have summoning sickness.", "unsick", {"card": "Selvala, Heart of the Wilds"}),
    ("Your commander is on the battlefield and doesn't have summoning sickness.", "commander_unsick", {}),
    ("Selvala has power 5 or greater.", "power", {"n": 5}),
    ("Selvala has at least two +1/+1 counters on it.", "counters", {"n": 2}),
    ("You control at least two additional creatures", "control", {"n": 2, "what": ("creature",), "extra": True}),
    ("You control eight or more lands.", "control", {"n": 8, "what": ("land",), "extra": False}),
    ("You control at least four Ninjas.", "control", {"n": 4, "what": ("ninja",)}),
    ("You control another Goblin, Orc or Army.", "control", {"n": 1, "what": ("goblin", "orc", "army"), "extra": True}),
    ("You control a Treasure.", "control", {"n": 1, "what": ("treasure",)}),
    ("You control at least one creature.", "control", {"n": 1, "what": ("creature",)}),
    ("You control a creature with power 5 or greater.", "creature_power", {"n": 5}),
    ("You control a creature that can attack this turn.", "attacker", {}),
    ("Creatures you control can tap to produce at least {3}.", "creature_mana", {"n": 3}),
    ("Your life total is at least 20.", "life", {"n": 20}),
    ("Your life total is 10 or higher.", "life", {"n": 10}),
    ("Your life total is higher than or equal to an opponent's.", "life_vs_opponent", {}),
    ("You have more life than an opponent.", "more_life", {}),
    ("You have at least two opponents.", "opponents", {"n": 2}),
    ("You have a card in hand.", "hand", {"n": 1}),
    ("You have an additional instant or sorcery card in hand.", "hand", {"n": 1, "what": ("instant", "sorcery")}),
    ("You have a land card in hand.", "land_in_hand", {}),
    ("Your library isn't empty.", "library", {}),
    ("You are able to play a land this turn.", "land_drop", {}),
])
def test_prerequisites_read_into_requirements(sentence, kind, extra):
    reading = read_prerequisites(sentence, PIECES)
    assert reading.assumed == [] and reading.unmodelled == []
    (req,) = reading.requirements
    assert req.kind == kind and req.text == sentence
    for key, value in extra.items():
        assert getattr(req, key) == value, key


def test_prerequisites_that_are_assumed_or_not_simulated():
    reading = read_prerequisites(
        "An opponent cannot block creatures you control. You have a way to draw a card.\n"
        "There is a creature on the battlefield. Kitsa does not have summoning sickness.", PIECES)
    assert reading.requirements == []
    assert [a.split(" (")[0] for a in reading.assumed] == ["An opponent cannot block creatures you control.",
                                                          "There is a creature on the battlefield."]
    # another card's summoning sickness is about a card that is not a piece
    assert reading.unmodelled == ["You have a way to draw a card.", "Kitsa does not have summoning sickness."]


def test_card_states_read_into_requirements():
    reading = read_state("Bear", "without summoning sickness and with power 5 or greater")
    assert [(r.kind, r.card, r.n) for r in reading.requirements] == [("unsick", "Bear", 0), ("power", "Bear", 5)]
    reading = read_state("Bear", "without summoning sickness and cannot be blocked by an opponent")
    assert [r.kind for r in reading.requirements] == ["unsick"] and len(reading.assumed) == 1
    assert read_state("Bear", "with two or more charge counters on it").unmodelled == ["Bear: with two or more charge counters on it"]


def test_combo_detail_carries_zones_states_and_prerequisites():
    combo = spellbook.combo_from_record(spellbook.two_card_records({"variants": [
        variant("p", ["Bear", "Sol Ring"], zones=("B", "BH"), states=("without summoning sickness", ""),
                notable="You control at least two other creatures. You have a way to gain life.")]})[0])
    d = combo_detail(combo)
    assert [(p.name, p.zones, p.state) for p in d.pieces] == [("Bear", "B", "without summoning sickness"), ("Sol Ring", "BH", "")]
    assert [r.kind for r in d.requirements] == ["unsick", "control"]
    assert d.unmodelled == ["You have a way to gain life."]


# ---------------------------------------------------------------------------
# Combo milestones
# ---------------------------------------------------------------------------

def test_combo_milestones_are_infinite_or_winning_combos():
    combos = [_combo(v) for v in ("1-2", "3-4", "5-6", "7-8")]
    ms, skipped = combo_milestones(combos, set(), opponents=3)
    assert [m.id for m in ms] == ["combo_1-2", "combo_3-4"] and skipped == []
    first, second = ms
    assert first.win and first.infinite and first.hand_pieces == ["Divination"] and first.mana_needed == "{2}{U}"
    assert not second.win and second.infinite  # infinite mana alone does not win
    # against one opponent, "target opponent loses the game" wins
    duel, _ = combo_milestones(combos, set(), opponents=1)
    assert "combo_7-8" in [m.id for m in duel] and next(m for m in duel if m.id == "combo_7-8").win


def test_a_combo_milestone_round_trips_its_detail():
    m = combo_milestones([_combo("3-4")], set(), 3)[0][0]
    d = m.as_dict()
    assert d["combo"]["infinite"] and d["combo"]["requirements"][0]["kind"] == "unsick"
    assert d["combo"]["pieces"][0] == {"name": "Bear", "zones": "B", "where": "battlefield", "state": "without summoning sickness"}


def test_content_counts_infinite_combos_and_combo_land_denial(make_deck):
    found = [_combo(v) for v in ("3-4", "5-6")]
    deck = make_deck(["1 Blue Commander", "40 Island", "1 Sol Ring", "1 Brainstorm", "57 Bear"], commander=["Blue Commander"])
    c = brackets.content(deck, found)
    (reason,) = c["reasons"]
    assert reason["bracket"] == 3 and reason["area"] == "combos" and reason["cards"] == ["Bear + Sol Ring"]
    assert brackets.content(deck, [_combo("5-6")])["reasons"] == []  # a combo that is not infinite does not count
    lock = brackets.content(deck, [_combo("9-10")])
    assert {r["area"]: r["bracket"] for r in lock["reasons"]} == {"combos": 3, "combo_land_denial": 4}


# ---------------------------------------------------------------------------
# Combo milestones in the engine
# ---------------------------------------------------------------------------

COMBO = Milestone("combo_1-2", "Combo: Sol Ring + Divination", "combo", cards=["Sol Ring", "Divination"],
                  win=True, auto=True, mana_needed="{2}{U}", hand_pieces=["Divination"])


def _run(deck, ms, iterations=1500, seed=21):
    s = settings(milestones=ms, iterations=iterations, seed=seed)
    s.validate()
    prep = engine.prepare(deck, s)
    return prep, engine.run([prep], s, s.seed, s.iterations, 1)[0]


def test_combo_is_ready_with_the_pieces_and_the_right_colours(make_deck):
    deck = make_deck(["1 Blue Commander", "40 Island", "1 Sol Ring", "1 Divination", "56 Bear"], commander=["Blue Commander"])
    prep, res = _run(deck, [COMBO])
    assert not prep.castable[deck.cid("Divination")]  # held in hand for the combo
    turns = res["milestones"][:, 0]
    assert (turns > 0).any()
    assert turns[turns > 0].min() >= 2  # turn 1: Sol Ring taps the only land, so no blue is left
    assert (turns <= 4).any()  # both pieces drawn early: ready within a few turns


def test_combo_mana_is_matched_by_colour_not_counted(make_deck):
    # Wastes and Sol Ring make plenty of mana, but never blue: the combo can never go off
    deck = make_deck(["1 Colourless Boss", "40 Wastes", "1 Sol Ring", "1 Divination", "56 Bear"], commander=["Colourless Boss"])
    _, res = _run(deck, [COMBO], iterations=500)
    assert (res["milestones"][:, 0] == 0).all()


def test_combo_needs_both_pieces(make_deck):
    no_divination = Milestone("c", "c", "combo", cards=["Sol Ring", "Bear"], win=True, mana_needed="{U}{U}{U}{U}{U}{U}{U}{U}")
    deck = make_deck(["1 Blue Commander", "40 Island", "1 Sol Ring", "58 Bear"], commander=["Blue Commander"])
    _, res = _run(deck, [no_divination], iterations=500)
    turns = res["milestones"][:, 0]
    assert turns[turns > 0].min() >= 8  # eight blue sources first, so never before turn 8


def _spellbook_milestone(mid, pieces, requirements=()):
    detail = ComboDetail(infinite=True, pieces=[ComboPiece(n, z) for n, z in pieces], requirements=list(requirements))
    return Milestone(mid, mid, "combo", cards=[n for n, _ in pieces], auto=True, combo=detail)


def test_summoning_sickness_waits_a_turn(make_deck):
    deck = make_deck(["1 Colourless Boss", "40 Wastes", "4 Bear", "55 Divination"], commander=["Colourless Boss"])
    pieces = [("Bear", "B"), ("Colourless Boss", "BC")]
    plain = _spellbook_milestone("plain", pieces)
    unsick = _spellbook_milestone("unsick", pieces, [Requirement("unsick", card="Bear")])
    _, res = _run(deck, [plain, unsick], iterations=800)
    a, b = res["milestones"][:, 0].astype(int), res["milestones"][:, 1].astype(int)
    bear_cast = res["cast"][:, deck.cid("Bear")].astype(int)
    both = (a > 0) & (b > 0)
    assert both.sum() > 50
    # the Bear must have been there since the turn began: the turn after it was cast at the earliest
    assert (b[both] == np.maximum(a[both], bear_cast[both] + 1)).all()
    assert (b[both] > a[both]).any()


def test_a_graveyard_piece_counts_once_it_has_been_cast(make_deck):
    deck = make_deck(["1 Blue Commander", "40 Island", "1 Sol Ring", "1 Divination", "56 Bear"], commander=["Blue Commander"])
    ms = _spellbook_milestone("gy", [("Divination", "G"), ("Blue Commander", "BC")])
    prep, res = _run(deck, [ms], iterations=600)
    assert prep.castable[deck.cid("Divination")]  # a graveyard piece is cast as usual, not held
    turns = res["milestones"][:, 0].astype(int)
    cast = res["cast"][:, deck.cid("Divination")].astype(int)
    assert (cast > 0).sum() > 30
    assert (turns == cast).all()  # ready the moment Divination resolves into the graveyard


def test_control_requirement_counts_the_battlefield(make_deck):
    deck = make_deck(["1 Colourless Boss", "40 Wastes", "1 Sol Ring", "58 Bear"], commander=["Colourless Boss"])
    one = _spellbook_milestone("one", [("Sol Ring", "B"), ("Colourless Boss", "BC")])
    three = _spellbook_milestone("three", [("Sol Ring", "B"), ("Colourless Boss", "BC")],
                                 [Requirement("control", n=3, what=("bear",), extra=True)])
    _, res = _run(deck, [one, three], iterations=500)
    a, b = res["milestones"][:, 0].astype(int), res["milestones"][:, 1].astype(int)
    assert ((b == 0) | (b >= a)).all() and (b > a).any()  # three Bears take longer than none


# ---------------------------------------------------------------------------
# Speed, early infinite combos and the estimate
# ---------------------------------------------------------------------------

def _speed(first_turns, kill=None):
    res = {"milestones": np.array([[t] for t in first_turns], dtype=np.int16)}
    if kill is not None:
        res["kill"] = np.array(kill, dtype=np.int8)
    return brackets.speed(res, [Milestone("w", "Win", "cast", cards=["x"], win=True)])


def test_speed_is_the_first_bracket_that_is_not_too_fast():
    assert _speed([3, 5, 7, 0])["bracket"] == 5  # 25% by turn 4 is too fast even for bracket 4
    sp = _speed([5, 7, 0, 0])
    assert sp["bracket"] == 4
    assert [r["win_by_pct"] for r in sp["rows"]] == [50.0, 50.0, 25.0, 0.0]
    assert _speed([10, 11, 0, 0])["bracket"] == 1
    assert _speed([9, 12, 12, 12, 12])["bracket"] == 1  # 20% by turn 9: under the 25% line
    assert _speed([9, 9, 12, 12])["bracket"] == 2  # 50% by turn 9: too fast for bracket 1


def test_turn_n_itself_counts_as_within_the_bracket():
    assert _speed([6, 6, 6, 6])["rows"][2] == {"bracket": 3, "turns": 6, "win_by_pct": 100.0, "too_fast": True}


def test_the_kill_clock_counts_when_it_comes_first():
    sp = _speed([0, 0, 0, 10], kill=[5, 7, 0, 0])  # the marked win is late; damage kills first in two games
    assert sp["kill_clock"] and sp["bracket"] == 4 and sp["won_pct"] == 75.0
    assert sp["first_by_kill_pct"] == round(100 * 2 / 3, 1)


def test_speed_with_only_the_kill_clock():
    res = {"milestones": np.zeros((4, 1), dtype=np.int16), "kill": np.array([0, 0, 10, 0], dtype=np.int8)}
    sp = brackets.speed(res, [Milestone("m", "M", "mana_available", amount=4)])
    assert sp["measured"] and sp["win_milestones"] == [] and sp["bracket"] == 1


def test_speed_not_measured_without_a_win_or_kill_clock():
    res = {"milestones": np.zeros((4, 1), dtype=np.int16)}
    sp = brackets.speed(res, [Milestone("m", "M", "mana_available", amount=4)])
    assert not sp["measured"] and sp["bracket"] is None


def _infinite(mid):
    return _spellbook_milestone(mid, [("A", "B"), ("B", "B")])


def test_early_infinite_combos():
    res = {"milestones": np.array([[5, 0], [6, 9], [0, 7], [0, 0]], dtype=np.int16)}
    early = brackets.early_infinite(res, [_infinite("a"), _infinite("b")])
    assert early["measured"] and early["turn"] == 6 and early["pct"] == 50.0 and early["too_early"]
    assert early["combos"] == [{"label": "a", "pct": 50.0}, {"label": "b", "pct": 0.0}]
    late = {"milestones": np.array([[7], [8], [0], [9]], dtype=np.int16)}
    assert not brackets.early_infinite(late, [_infinite("a")])["too_early"]
    assert not brackets.early_infinite(late, [Milestone("m", "M", "mana_available", amount=4)])["measured"]


@pytest.mark.parametrize("stated, relation", [(None, "unsure"), (3, "higher"), (4, "same"), (5, "lower")])
def test_estimate_relation(stated, relation):
    content = {"reasons": [brackets.make_reason(3, "game_changers", "gc", ["A"])], "game_changers": ["A"],
               "mass_land_denial": [], "extra_turns": [], "combos": [], "floor": 3}
    est = brackets.estimate(content, _speed([5, 7, 0, 0]), stated, None)
    assert est["estimate"] == 4 and est["relation"] == relation
    assert [r["area"] for r in est["reasons"]] == ["speed", "game_changers"]  # highest first


def test_estimate_adds_the_early_combo_reason():
    content = {"reasons": [brackets.make_reason(3, "combos", "infinite", ["A + B"])], "game_changers": [],
               "mass_land_denial": [], "extra_turns": [], "combos": [], "floor": 3}
    early = {"measured": True, "turn": 6, "pct": 40.0, "too_early": True, "combos": [{"label": "Combo: A + B", "pct": 40.0}],
             "too_fast_pct": 25.0}
    est = brackets.estimate(content, _speed([0, 0, 0, 0]), 3, None, early)
    assert est["estimate"] == 4 and est["reasons"][0]["area"] == "early_combos" and est["reasons"][0]["cards"] == ["A + B (40%)"]


# ---------------------------------------------------------------------------
# The whole check
# ---------------------------------------------------------------------------

def test_check_adds_combos_and_uses_the_estimate_when_not_sure(make_deck, index):
    deck = make_deck(["1 Blue Commander", "40 Island", "1 Sol Ring", "1 Divination", "56 Bear"], commander=["Blue Commander"])
    four = Milestone("four", "Four mana", "mana_available", amount=4, target_turn=4)
    s = settings(milestones=[four], iterations=1500, seed=9, bracket=None)
    s.validate()
    report = run_check(deck, s, index, workers=1, combos=_index())
    ck = report["check"]
    b = ck["bracket"]
    assert len(s.milestones) == 1  # the caller's settings are left alone
    assert b["combos_checked"] and b["estimate"] >= 3  # an infinite combo
    assert any(r["area"] == "combos" for r in b["reasons"])
    row = next(c for c in b["combos"] if c["id"] == "1-2")
    assert row["simulated"] and row["held_in_hand"] == ["Divination"] and row["counts_as_win"]
    assert 0 < row["ready_pct"] <= 100 and row["unmodelled"] == []
    bear_row = next(c for c in b["combos"] if c["id"] == "3-4")
    assert bear_row["checked"] == ["Bear: without summoning sickness"] and not bear_row["counts_as_win"]
    combo_status = next(m for m in ck["milestones"] if m["id"] == "combo_1-2")
    assert combo_status["auto"] and combo_status["win"] and combo_status["target_turn"] is None
    assert b["relation"] == "unsure" and b["early_combos"]["measured"]
    assert ck["on_track_pct"] == BRACKET_ON_TRACK_PCT[b["estimate"]]
    assert ck["on_track_basis"] == f"estimated bracket {b['estimate']}, as you were not sure"
    for e in ck["experiments"]:  # combo milestones feed the estimate, not the experiments
        assert [r["id"] for r in e["milestones"]] == ["four"]
    text = render_check_text(report)
    assert "BRACKET" in text and "Commander Spellbook" in text and "Sol Ring + Divination" in text
    assert "checked: Bear: without summoning sickness" in text


def test_check_with_a_stated_bracket_keeps_its_bar(make_deck, index):
    deck = make_deck(["1 Blue Commander", "40 Island", "1 Sol Ring", "1 Divination", "56 Bear"], commander=["Blue Commander"])
    s = settings(milestones=[Milestone("four", "Four mana", "mana_available", amount=4, target_turn=4)], iterations=300, bracket=2)
    ck = run_check(deck, s, index, workers=1, experiments=False, combos=_index())["check"]
    assert ck["on_track_pct"] == 65.0 and ck["bracket"]["relation"] == "higher"
    assert ck["bracket"]["headline"].startswith("You picked bracket 2, but the deck plays like at least bracket")


def test_check_without_combo_data_says_so(make_deck, index):
    deck = make_deck(["1 Blue Commander", "40 Island", "59 Bear"], commander=["Blue Commander"])
    s = settings(milestones=[Milestone("four", "Four mana", "mana_available", amount=4, target_turn=4)], iterations=200, bracket=3)
    b = run_check(deck, s, index, workers=1, experiments=False)["check"]["bracket"]
    assert not b["combos_checked"] and any("not checked" in n for n in b["notes"])
