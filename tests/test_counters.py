"""Counters (goldfish.cards.counters, goldfish.engine.counters): replacements
that add and double counters, the counters a creature enters with, riot,
evolve, and doubling the counters a permanent has."""

import numpy as np
import pytest

from conftest import CARDS, EM, rec, settings
from goldfish.cards import build_card_model
from goldfish.cards.fidelity import FULL, text_read
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck
from goldfish.engine import Game, MulliganPolicy, prepare
from goldfish.mana.colours import WUBRG

COUNTER_CARDS = [
    rec("Scales", "Enchantment", "{G}", "If one or more +1/+1 counters would be put on a creature you control, that many plus one "
        "+1/+1 counters are put on it instead.", 1),
    rec("Season", "Enchantment", "{3}{G}", "If an effect would create one or more tokens under your control, it creates twice that "
        "many of those tokens instead.\nIf an effect would put one or more counters on a permanent you control, it puts twice that "
        "many of those counters on that permanent instead.", 4),
    rec("Mimic", f"Artifact Creature {EM} Shapeshifter", "{2}", "As this creature enters, choose a creature type.\nThis creature is "
        "the chosen type in addition to its other types.\nEach other creature you control of the chosen type enters with an "
        "additional +1/+1 counter on it.", 2, pt=(2, 1)),
    rec("Rhythm", "Enchantment", "{1}{R}{G}", "Creature spells you control can't be countered.\nNontoken creatures you control have "
        "riot. (They enter with your choice of a +1/+1 counter or haste.)", 3),
    rec("Big Bear", f"Creature {EM} Bear", "{4}", "", 4, pt=(4, 4)),
    rec("Grower", f"Creature {EM} Hydra", "{3}", "This creature enters with two +1/+1 counters on it.\nWhenever this creature "
        "attacks, double the number of +1/+1 counters on each creature you control.", 3, pt=(0, 0)),
    rec("Mage", f"Creature {EM} Human Wizard", "{2}", "Evolve\nWhenever a +1/+1 counter is put on this creature, you may draw a "
        "card.", 2, pt=(1, 1), keywords=("Evolve",)),
    rec("Walker", f"Legendary Planeswalker {EM} Test", "{3}", "+1: Draw a card.", 3),
    rec("Pinger", f"Artifact Creature {EM} Construct", "{2}", "This creature enters with two +1/+1 counters on it.\nRemove a "
        "+1/+1 counter from this creature: It deals 1 damage to any target.", 2, pt=(0, 0)),
    rec("Hoard", "Artifact", "{2}", "This artifact enters with a gold counter on it.\n{T}, Remove a gold counter from this "
        "artifact: Draw a card.", 2),
    rec("Henge", "Legendary Artifact", "{7}", "This spell costs {X} less to cast, where X is the greatest power among creatures you "
        "control.\n{T}: Add {G}{G}. You gain 2 life.\nWhenever a nontoken creature you control enters, put a +1/+1 counter on it "
        "and draw a card.", 7),
    rec("Hunger", f"Creature {EM} Elder Dinosaur", "{6}", "This spell costs {1} less to cast for each creature you control.", 6,
        pt=(6, 6)),
]


@pytest.fixture(scope="module")
def index():
    walker = next(r for r in COUNTER_CARDS if r["name"] == "Walker")
    walker["loyalty"] = "3"
    return CardIndex(CARDS + COUNTER_CARDS)


def model(index, name):
    return build_card_model(index.lookup(name).record, WUBRG)


def game(index, lines):
    deck = build_deck("\n".join(["Commander", "1 Colourless Boss", "Deck", *lines]), index, name="t",
                      commander_names=["Colourless Boss"])
    s = settings(keep_lands=[(0, 7)], horizon=3, screw_turn=1, flood_turn=1)
    g = Game(prepare(deck, s), s, MulliganPolicy(s), np.random.default_rng(0))
    g.opening_hand()
    g.hand, g.library, g.turn = [], [deck.cid("Wastes")] * 30, 1
    g.command_zone = []
    return g, deck


def test_counter_statics_are_read(index):
    (scales,) = model(index, "Scales").counter_replacements
    assert scales.plus == 1 and scales.times == 1 and scales.counter == "+1/+1" and scales.types == frozenset({"creature"})
    season = model(index, "Season")
    (double,) = season.counter_replacements
    assert double.times == 2 and double.counter == "" and not double.types and season.token_doublers
    mimic = model(index, "Mimic")
    (entry,) = mimic.entry_counters
    assert entry.chosen and entry.another and mimic.is_chosen_type and text_read(mimic) == FULL
    rhythm = model(index, "Rhythm")
    assert rhythm.riot_grants and rhythm.riot_grants[0].nontoken and text_read(rhythm) == FULL


def test_a_spell_that_costs_less_itself(index):
    henge = model(index, "Henge")
    assert henge.self_reduction is not None and text_read(henge) == FULL
    g, deck = game(index, ["1 Henge", "1 Hunger", "1 Big Bear", "97 Wastes"])
    assert g.reduction(deck.cid("Henge")) == 0 and g.reduction(deck.cid("Hunger")) == 0
    g.enter(deck.cid("Big Bear"))
    g.create_creature_tokens(2, 1)
    assert g.reduction(deck.cid("Henge")) == 4  # the Bear's power
    assert g.reduction(deck.cid("Hunger")) == 3  # three creatures


def test_the_great_henge_puts_its_counter_on_the_creature_that_entered(index):
    g, deck = game(index, ["1 Henge", "1 Big Bear", "98 Wastes"])
    henge = g.enter(deck.cid("Henge"))
    bear = g.enter(deck.cid("Big Bear"))
    assert bear.counters == 1 and henge.counters == 0


def test_adders_go_first_then_doublers(index):
    g, deck = game(index, ["60 Wastes", "1 Scales", "1 Season", "36 Bear"])
    g.enter(deck.cid("Scales"))
    g.enter(deck.cid("Season"))
    bear = g.enter(deck.cid("Bear"))
    g._put_counters(bear, "+1/+1", 1)
    assert bear.counters == 4  # (1 + 1) * 2


def test_counters_a_creature_enters_with_are_put_on_it(index):
    g, deck = game(index, ["60 Wastes", "1 Scales", "1 Grower", "37 Bear"])
    g.enter(deck.cid("Scales"))
    assert g.enter(deck.cid("Grower")).counters == 3
    g2, deck2 = game(index, ["60 Wastes", "1 Season", "1 Walker", "37 Bear"])
    g2.enter(deck2.cid("Season"))
    assert g2.enter(deck2.cid("Walker")).loyalty == 6  # Doubling Season doubles starting loyalty


def test_the_chosen_type_enters_with_more(index):
    g, deck = game(index, ["60 Wastes", "1 Mimic", "1 Big Bear", "37 Bear"])
    g.prep.chosen_type = "bear"
    g.enter(deck.cid("Mimic"))
    assert g.enter(deck.cid("Bear")).counters == 1
    tokens = g.create_creature_tokens(1, 1, kinds=("creature", "bear"))
    assert tokens[0].counters == 1


def test_riot_takes_haste_on_a_big_creature_before_combat(index):
    g, deck = game(index, ["60 Wastes", "1 Rhythm", "1 Big Bear", "37 Bear"])
    g.enter(deck.cid("Rhythm"))
    big = g.enter(deck.cid("Big Bear"))
    assert not big.sick and big.counters == 0
    small = g.enter(deck.cid("Bear"))
    assert small.sick and small.counters == 1
    g.combat_done = True
    late = g.enter(deck.cid("Big Bear"))
    assert late.counters == 1


def test_doubling_counters_and_evolve(index):
    g, deck = game(index, ["60 Wastes", "1 Grower", "1 Mage", "1 Big Bear", "36 Bear"])
    grower = g.enter(deck.cid("Grower"))
    g._do_double_counters(g.cards[grower.cid].triggers[0].effects[0], None)
    assert grower.counters == 4
    mage = g.enter(deck.cid("Mage"))
    hand = len(g.hand)
    g.enter(deck.cid("Big Bear"))
    assert mage.counters == 1 and len(g.hand) == hand + 1  # evolved, then drew
    g.enter(deck.cid("Bear"))  # a 2/2 is not bigger than the 2/2 Mage
    assert mage.counters == 1


def test_counters_removed_as_a_cost(index):
    g, deck = game(index, ["60 Wastes", "1 Pinger", "1 Hoard", "37 Bear"])
    pinger = g.enter(deck.cid("Pinger"))
    (ping,) = g.cards[pinger.cid].activated
    assert ping.remove == "+1/+1" and ping.remove_n == 1
    assert not g._remove_ok(pinger, ping)  # the counters attack every turn: not spent on 1 damage of 40
    g.opponents[0].life = 2
    g._use(pinger, ping)
    assert not g.opponents[0].alive and pinger.counters == 0
    hoard = g.enter(deck.cid("Hoard"))
    assert hoard.named_count("gold") == 1
    hand = len(g.hand)
    g._use(hoard, g.cards[hoard.cid].activated[0])
    assert len(g.hand) == hand + 1 and hoard.named_count("gold") == 0


def test_skullclamp_kills_a_token_for_two_cards(index):
    from conftest import rec as make

    clamp = make("Clamp", f"Artifact {EM} Equipment", "{1}", "Equipped creature gets +1/-1.\nWhenever equipped creature dies, draw "
                 "two cards.\nEquip {1}", 1)
    local = CardIndex(CARDS + COUNTER_CARDS + [clamp])
    assert text_read(build_card_model(local.lookup("Clamp").record, WUBRG)) == FULL
    g, deck = game(local, ["1 Clamp", "1 Big Bear", "98 Wastes"])
    q = g.enter(deck.cid("Clamp"))
    bear = g.enter(deck.cid("Big Bear"))
    g.create_creature_tokens(1, 1, toughness=1)
    g.put_land(deck.cid("Wastes"))
    hand = len(g.hand)
    assert g._clamp()
    assert not any(p.token for p in g.battlefield) and bear in g.battlefield
    assert len(g.hand) == hand + 2 and q.attached_to is None
    assert not g._clamp()  # no token left, and the Bear is never clamped to death
