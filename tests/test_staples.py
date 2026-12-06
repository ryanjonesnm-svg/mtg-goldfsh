"""Common Commander staples whose text the simulator now reads: land searches
over a list of basic types, battle lands, sacrifice-to-fetch ramp, equipment
that gives haste, and cost reducers."""

import numpy as np
import pytest

from conftest import CARDS, EM, rec, settings
from goldfish import engine
from goldfish.cards import build_card_model
from goldfish.config import Milestone
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck
from goldfish.engine import prepare
from goldfish.engine.prepared import chosen_creature_type
from goldfish.mana.colours import mask_of

STAPLES = [
    rec("Forest", f"Basic Land {EM} Forest", oracle="({T}: Add {G}.)", identity="G", produced="G"),
    rec("Farseek", "Sorcery", "{1}{G}", "Search your library for a Plains, Island, Swamp, or Mountain card, put it onto the battlefield "
        "tapped, then shuffle.", 2, "G", "G"),
    rec("Cinder Glade", f"Land {EM} Mountain Forest", oracle="({T}: Add {R} or {G}.)\nThis land enters tapped unless you control two "
        "or more basic lands.", identity="RG", produced="RG"),
    rec("Sakura-Tribe Elder", f"Creature {EM} Snake Shaman", "{1}{G}", "Sacrifice this creature: Search your library for a basic land "
        "card, put that card onto the battlefield tapped, then shuffle.", 2, "G", "G", pt=(1, 1)),
    rec("Wayfarer's Bauble", "Artifact", "{1}", "{2}, {T}, Sacrifice this artifact: Search your library for a basic land card, put it "
        "onto the battlefield tapped, then shuffle.", 1),
    rec("Myriad Landscape", "Land", oracle="This land enters tapped.\n{T}: Add {C}.\n{2}, {T}, Sacrifice this land: Search your library "
        "for up to two basic land cards that share a land type, put them onto the battlefield tapped, then shuffle.", produced="C"),
    rec("Swiftfoot Boots", f"Artifact {EM} Equipment", "{2}", "Equipped creature has hexproof and haste. (It can't be the target of "
        "spells or abilities your opponents control.)\nEquip {1}", 2),
    rec("Blank Rock", "Artifact", "{2}", "", 2),
    rec("Blank Idol", "Artifact", "{3}", "", 3),
    rec("Sapphire Medallion", "Artifact", "{2}", "Blue spells you cast cost {1} less to cast.", 2),
    rec("Herald's Horn", "Artifact", "{3}", "As this artifact enters, choose a creature type.\nCreature spells you cast of the chosen "
        "type cost {1} less to cast.\nAt the beginning of your upkeep, look at the top card of your library.", 3),
    rec("Blue Ogre", f"Creature {EM} Ogre", "{2}{U}", "", 3, "U", "U", pt=(3, 3)),
    rec("Big Golem", f"Artifact Creature {EM} Golem", "{4}", "", 4, pt=(6, 6)),
]
FIVE = mask_of(["W", "U", "B", "R", "G"])


@pytest.fixture(scope="module")
def staples_index():
    return CardIndex(CARDS + STAPLES)


def model(index, name):
    return build_card_model(index.lookup(name).record, FIVE)


def deck_of(index, lines, commander="Colourless Boss"):
    return build_deck("\n".join(["Commander", f"1 {commander}", "Deck", *lines]), index, name="t", commander_names=[commander])


def test_a_search_over_a_list_of_basic_types(staples_index):
    m = model(staples_index, "Farseek")
    assert m.tier == 2 and not m.notes
    (e,) = m.effects
    assert e.kind == "land_search" and e.tapped and e.n == 1
    assert e.land.subtypes == frozenset({"plains", "island", "swamp", "mountain"}) and not e.land.basic_only


def test_battle_lands_need_two_basics(staples_index):
    m = model(staples_index, "Cinder Glade")
    assert m.lands[0].etb == ("min_basic_lands", 2) and not m.notes


@pytest.mark.parametrize("name, n, mana", [("Sakura-Tribe Elder", 1, False), ("Wayfarer's Bauble", 1, True), ("Myriad Landscape", 2, True)])
def test_sacrifice_to_fetch_is_read(staples_index, name, n, mana):
    m = model(staples_index, name)
    (a,) = m.activated
    assert a.sacrifice and (a.cost is not None) == mana
    assert [(e.kind, e.n) for e in a.effects] == [("land_search", n)]
    assert not any(n.startswith(("ignored", "search not modelled", "sacrifices itself")) for n in m.notes)


def test_a_fetch_land_is_not_also_an_ability(staples_index):
    m = model(staples_index, "Evolving Wilds")
    assert m.lands[0].fetch is not None and not m.activated


def test_sacrifice_to_fetch_ramps(staples_index):
    s = settings(iterations=600)
    elder = deck_of(staples_index, ["30 Forest", "30 Sakura-Tribe Elder", "39 Bear"])
    bears = deck_of(staples_index, ["30 Forest", "69 Bear"])
    with_elder, without = (engine.run([prepare(d, s)], s, s.seed, s.iterations, 1)[0] for d in (elder, bears))
    assert with_elder["lands"][:, 4].mean() > without["lands"][:, 4].mean() + 0.5


def test_haste_equipment_lets_a_new_creature_attack(staples_index):
    s = settings(iterations=400)
    boots = deck_of(staples_index, ["40 Wastes", "20 Swiftfoot Boots", "39 Big Golem"])
    rocks = deck_of(staples_index, ["40 Wastes", "20 Blank Rock", "39 Big Golem"])
    with_boots, without = (engine.run([prepare(d, s)], s, s.seed, s.iterations, 1)[0] for d in (boots, rocks))
    assert model(staples_index, "Swiftfoot Boots").boosts[0].keywords == frozenset({"haste"})
    # a Golem cast with Boots on the battlefield attacks the turn it arrives
    assert with_boots["opp_life_lost"][:, 6].mean() > without["opp_life_lost"][:, 6].mean()
    assert np.all(with_boots["mana"] == without["mana"])  # same shuffles, same lands: only combat differs


def test_cost_reducers_are_read(staples_index):
    (r,) = model(staples_index, "Sapphire Medallion").cost_reductions
    assert r.amount == 1 and r.applies(frozenset({"creature"}), frozenset({"ogre"}), 2, None)  # 2: blue
    assert not r.applies(frozenset({"artifact"}), frozenset(), 0, None)
    horn = model(staples_index, "Herald's Horn")
    (h,) = horn.cost_reductions
    assert h.chosen_type and h.types == frozenset({"creature"})
    assert h.applies(frozenset({"creature"}), frozenset({"ogre"}), 2, "ogre") and not h.applies(frozenset({"creature"}), frozenset({"bear"}), 0, "ogre")
    assert not any(n.startswith("ignored: 'as cardname enters") for n in horn.notes)


@pytest.mark.parametrize("reducer, blank, turn", [("Sapphire Medallion", "Blank Rock", 5), ("Herald's Horn", "Blank Idol", 6)])
def test_cost_reducers_speed_the_deck_up(staples_index, reducer, blank, turn):
    """Against a blank card of the same cost, over the same shuffles."""
    s = settings(iterations=600, milestones=[Milestone("ogres", "Five Ogres", "count_type", card_type="creature", count=5)])
    fast = deck_of(staples_index, ["38 Island", f"12 {reducer}", "49 Blue Ogre"], commander="Blue Commander")
    slow = deck_of(staples_index, ["38 Island", f"12 {blank}", "49 Blue Ogre"], commander="Blue Commander")
    assert chosen_creature_type(fast) == "ogre"
    a, b = (engine.run([prepare(d, s)], s, s.seed, s.iterations, 1)[0]["milestones"][:, 0] for d in (fast, slow))
    reached = lambda turns, t: float(((turns > 0) & (turns <= t)).mean())  # noqa: E731
    assert reached(a, turn) > reached(b, turn) + 0.05
