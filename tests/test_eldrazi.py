"""Reading an Eldrazi deck: text that only acts on opponents is set aside
(goldfish.cards.opponent_only), Eldrazi Spawn are mana, cast triggers filter
by mana value (Kozilek's Unsealing), a reducer counts only the first spell
each turn (Conduit of Ruin), triggered abilities search, and a "modified"
creature is one with counters or something attached."""

import numpy as np
import pytest

from conftest import CARDS, EM, rec, settings
from goldfish.cards import build_card_model
from goldfish.cards.fidelity import FULL, text_read
from goldfish.cards.roles import REMOVAL
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck
from goldfish.engine import Game, MulliganPolicy, prepare
from goldfish.mana.colours import WUBRG
from goldfish.mana.cost import parse_cost

SPAWN = 'They have "Sacrifice this creature: Add {C}."'
ELDRAZI_CARDS = [
    rec("Spawn Maker", "Sorcery", "{1}", f"Create two 0/1 colorless Eldrazi Spawn creature tokens. {SPAWN}", 1),
    rec("Unsealing", "Enchantment", "{1}", "Whenever you cast a creature spell with mana value 4, 5, or 6, create two 0/1 colorless "
        'Eldrazi Spawn creature tokens with "Sacrifice this creature: Add {C}."\nWhenever you cast a creature spell with mana value '
        "7 or greater, draw three cards.", 1),
    rec("Mid Drone", f"Creature {EM} Eldrazi Drone", "{5}", "", 5, pt=(5, 5)),
    rec("Big Drone", f"Creature {EM} Eldrazi Drone", "{7}", "", 7, pt=(7, 7)),
    rec("Conduit", f"Creature {EM} Eldrazi", "{6}", "When you cast this spell, you may search your library for a colorless creature "
        "card with mana value 7 or greater, reveal it, then shuffle and put that card on top.\nThe first creature spell you cast "
        "each turn costs {2} less to cast.", 6, pt=(5, 5)),
    rec("Seeker Relic", "Artifact", "{1}", "Whenever you cast a creature spell, search your library for a basic land card, put it "
        "onto the battlefield tapped, then shuffle.", 1),
    rec("Chupa", f"Creature {EM} Horror", "{4}", "When this creature enters, destroy target creature an opponent controls.", 4,
        pt=(2, 2)),
    rec("O Ring", "Enchantment", "{2}", "When this enchantment enters, exile another target nonland permanent.\nWhen this "
        "enchantment leaves the battlefield, return the exiled card to the battlefield under its owner's control.", 2),
    rec("Mill Titan", f"Creature {EM} Eldrazi", "{10}", "Whenever this creature attacks, defending player exiles the top twenty "
        "cards of their library.", 10, pt=(10, 10)),
    rec("Blocker Bait", f"Creature {EM} Eldrazi", "{8}", "All creatures able to block this creature do so.\nWard {2}", 8,
        pt=(10, 8)),
    rec("Edict", "Instant", "{1}", "Each opponent sacrifices a creature.", 2),
    rec("Doom", "Instant", "{3}", "This spell deals 2 damage to each opponent. Each opponent sacrifices a creature with the "
        "greatest power among creatures they control.", 3),
    rec("Kodama", f"Creature {EM} Spirit", "{2}", "Whenever a modified creature you control deals combat damage to a player, "
        "search your library for a basic land card, put it onto the battlefield tapped, then shuffle.", 2, pt=(3, 3)),
]


@pytest.fixture(scope="module")
def index():
    return CardIndex(CARDS + ELDRAZI_CARDS)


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


def test_text_that_only_acts_on_opponents_is_set_aside(index):
    chupa = model(index, "Chupa")
    assert chupa.tier == 2 and text_read(chupa) == FULL and chupa.role != REMOVAL
    assert any(n.startswith("no effect in a goldfish (removal") for n in chupa.notes)
    assert model(index, "O Ring").role == REMOVAL  # its removal is set aside, and it is still held
    bait = model(index, "Blocker Bait")
    assert bait.tier == 2 and text_read(bait) == FULL
    (attack,) = model(index, "Mill Titan").triggers  # exiling the top of a library is a mill: read, not set aside
    assert attack.event == "attacks" and attack.effects[0].kind == "mill_one"
    assert model(index, "Edict").role == REMOVAL
    doom = model(index, "Doom")  # its damage is read for the kill clock, so it is not held
    assert doom.role != REMOVAL and doom.effects and text_read(doom) == FULL


def test_eldrazi_spawn_are_mana_even_while_summoning_sick(index):
    g, deck = game(index, ["60 Wastes", "1 Spawn Maker", "38 Bear"])
    g.resolve(deck.cid("Spawn Maker"))
    spawn = [p for p in g.battlefield if p.token]
    assert len(spawn) == 2 and all(p.sick for p in spawn)
    assert len(g.pool()[0]) == 2
    assert g.pay(parse_cost("{2}"))
    assert not any(p.token for p in g.battlefield)  # sacrificed for the mana


def test_cast_triggers_filter_by_mana_value(index):
    g, deck = game(index, ["60 Wastes", "1 Unsealing", "1 Mid Drone", "1 Big Drone", "36 Bear"])
    for _ in range(14):
        g.put_land(deck.cid("Wastes"))
    g.enter(deck.cid("Unsealing"))
    bear, mid, big = deck.cid("Bear"), deck.cid("Mid Drone"), deck.cid("Big Drone")
    g.hand = [bear, mid, big]
    assert g.cast(bear, 0) and not any(p.token for p in g.battlefield) and len(g.hand) == 2
    assert g.cast(mid, 0) and sum(1 for p in g.battlefield if p.token) == 2
    assert g.cast(big, 0) and len(g.hand) == 3


def test_a_first_spell_reducer_counts_once_a_turn(index):
    conduit = model(index, "Conduit")
    (reducer,) = conduit.cost_reductions
    assert reducer.first and reducer.amount == 2 and reducer.types == frozenset({"creature"})
    (cast,) = conduit.triggers
    assert cast.event == "cast" and cast.effects[0].kind == "tutor" and cast.effects[0].dest == "top"
    g, deck = game(index, ["60 Wastes", "1 Conduit", "1 Mid Drone", "37 Bear"])
    for _ in range(5):
        g.put_land(deck.cid("Wastes"))
    g.enter(deck.cid("Conduit"))
    mid = deck.cid("Mid Drone")
    assert g.reduction(mid) == 2
    g.hand = [deck.cid("Bear")]
    assert g.cast(deck.cid("Bear"), 0)
    assert g.reduction(mid) == 0


def test_a_triggered_ability_searches(index):
    g, deck = game(index, ["60 Wastes", "1 Seeker Relic", "38 Bear"])
    g.enter(deck.cid("Seeker Relic"))
    g.put_land(deck.cid("Wastes"))
    g.hand = [deck.cid("Bear")]
    assert g.cast(deck.cid("Bear"), 0)
    assert sum(1 for p in g.battlefield if p.is_land) == 2


def test_a_modified_creature_has_counters_or_something_attached(index):
    g, deck = game(index, ["60 Wastes", "1 Kodama", "38 Bear"])
    kodama = g.enter(deck.cid("Kodama"))
    bear = g.enter(deck.cid("Bear"))
    (trig,) = g.cards[kodama.cid].triggers
    assert not g._matches(trig, kodama, bear, None)
    g._put_counters(bear, "+1/+1", 1)
    assert g._matches(trig, kodama, bear, None)
