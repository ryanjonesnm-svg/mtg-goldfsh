"""Step 1 of card coverage: triggers and abilities that ramp, draw or build.
Landfall mana, sacrificing a card for value, "the chosen type", power
filters on entering creatures, magecraft, and spells with a sacrifice cost.
Later: a spell of the chosen type copied, opponents sacrificing (nothing in a
goldfish), and a token made only when you control none of its type."""

import numpy as np
import pytest

from conftest import CARDS, EM, rec, settings
from goldfish import engine
from goldfish.cards import build_card_model
from goldfish.cards.effect_model import CHOSEN_TYPE
from goldfish.cards.fidelity import FULL, text_read
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck
from goldfish.engine import prepare
from goldfish.mana.colours import mask_of

CARDS_HERE = [
    rec("Forest", f"Basic Land {EM} Forest", oracle="({T}: Add {G}.)", identity="G", produced="G"),
    rec("Lotus Cobra", f"Creature {EM} Snake", "{1}{G}", f"Landfall {EM} Whenever a land you control enters, add one mana of any color.",
        2, "G", "G", pt=(2, 1)),
    rec("Green Snake", f"Creature {EM} Snake", "{1}{G}", "", 2, "G", "G", pt=(2, 1)),
    rec("Mind Stone", "Artifact", "{2}", "{T}: Add {C}.\n{1}, {T}, Sacrifice this artifact: Draw a card.", 2, produced="C"),
    rec("Garruk's Uprising", "Enchantment", "{2}{G}", "When this enchantment enters, if you control a creature with power 4 or greater, "
        "draw a card.\nCreatures you control have trample.\nWhenever a creature you control with power 4 or greater enters, draw a card.",
        3, "G", "G"),
    rec("Vanquisher's Banner", "Artifact", "{5}", "As this artifact enters, choose a creature type.\nCreatures you control of the chosen "
        "type get +1/+1.\nWhenever you cast a creature spell of the chosen type, draw a card.", 5),
    rec("Kindred Discovery", "Enchantment", "{3}{U}{U}", "As this enchantment enters, choose a creature type.\nWhenever a creature you "
        "control of the chosen type enters or attacks, draw a card.", 5, "U", "U"),
    rec("Archmage Emeritus", f"Creature {EM} Human Wizard", "{2}{U}{U}", f"Magecraft {EM} Whenever you cast or copy an instant or "
        "sorcery spell, draw a card.", 4, "U", "U", pt=(2, 2)),
    rec("Deadly Dispute", "Instant", "{1}{B}", "As an additional cost to cast this spell, sacrifice an artifact or creature.\nDraw two "
        "cards and create a Treasure token.", 2, "B", "B"),
    rec("Harrow", "Instant", "{2}{G}", "As an additional cost to cast this spell, sacrifice a land.\nSearch your library for up to two "
        "basic land cards, put them onto the battlefield, then shuffle.", 3, "G", "G"),
    rec("Blue Ogre", f"Creature {EM} Ogre", "{2}{U}", "", 3, "U", "U", pt=(3, 3)),
    rec("Ogre Mirror", "Enchantment", "{2}{U}{U}", "As this enchantment enters, choose a creature type.\nWhenever you cast a spell "
        "of the chosen type, copy that spell. (A copy of a permanent spell becomes a token.)", 4, "U", "U"),
    rec("Grim Pact", "Enchantment", "{4}{B}{B}{B}", "Whenever a creature you control dies, each other player sacrifices a creature of "
        "their choice.", 7, "B", "B"),
    rec("Snake Charmer", f"Creature {EM} Human Shaman", "{2}{B}", "At the beginning of each upkeep, if you control no Snakes, create a "
        "1/1 black Snake creature token with deathtouch.", 3, "B", "B", pt=(2, 2)),
]
FIVE = mask_of(["W", "U", "B", "R", "G"])


@pytest.fixture(scope="module")
def idx():
    return CardIndex(CARDS + CARDS_HERE)


def model(index, name):
    return build_card_model(index.lookup(name).record, FIVE)


def deck_of(index, lines, commander="Colourless Boss"):
    return build_deck("\n".join(["Commander", f"1 {commander}", "Deck", *lines]), index, name="t", commander_names=[commander])


def run(deck, s):
    return engine.run([prepare(deck, s)], s, s.seed, s.iterations, 1)[0]


def game(deck):
    """A game at its start, with an empty hand."""
    s = settings(keep_lands=[(0, 7)], horizon=1, screw_turn=1, flood_turn=1)
    g = engine.Game(prepare(deck, s), s, engine.MulliganPolicy(s), np.random.default_rng(0))
    g.opening_hand()
    g.hand = []
    return g


def test_landfall_mana(idx):
    (t,) = model(idx, "Lotus Cobra").triggers
    assert t.event == "enters" and t.filter == frozenset({"land"})
    assert [(e.kind, e.n, e.mana) for e in t.effects] == [("add_mana", 1, 31)]
    s = settings(iterations=500)
    cobra = run(deck_of(idx, ["38 Forest", "61 Lotus Cobra"]), s)
    snake = run(deck_of(idx, ["38 Forest", "61 Green Snake"]), s)
    assert cobra["mana"][:, 3].mean() > snake["mana"][:, 3].mean() + 0.3  # same shuffles: only the landfall mana differs


def test_a_rock_is_cashed_in_for_a_card(idx):
    m = model(idx, "Mind Stone")
    (a,) = m.activated
    assert a.sacrifice and a.tap and [e.kind for e in a.effects] == ["draw"]
    assert not any("never used" in n for n in m.notes)


def test_power_filters_and_magecraft(idx):
    (t,) = model(idx, "Garruk's Uprising").triggers
    assert t.event == "enters" and t.min_power == 4
    (cast,) = model(idx, "Archmage Emeritus").triggers
    assert cast.event == "cast" and cast.filter == frozenset({"instant", "sorcery"})


def test_the_chosen_type_is_the_decks_most_common(idx):
    deck = deck_of(idx, ["38 Island", "1 Vanquisher's Banner", "1 Kindred Discovery", "59 Blue Ogre"], commander="Blue Commander")
    prep = prepare(deck, settings())
    banner, discovery = deck.cid("Vanquisher's Banner"), deck.cid("Kindred Discovery")
    assert [b.subtypes for b in prep.boosts[banner]] == [frozenset({"ogre"})]
    assert prep.listeners["cast"][banner][0].requires == frozenset({"ogre"})
    assert {t.event for t in prep.listeners["enters"][discovery] + prep.listeners["attacks"][discovery]} == {"enters", "attacks"}
    for name in ("Vanquisher's Banner", "Kindred Discovery"):
        assert not any(n.startswith("ignored") for n in model(idx, name).notes)


def test_a_spell_of_the_chosen_type_is_copied(idx):
    (t,) = model(idx, "Ogre Mirror").triggers
    assert t.event == "cast" and t.requires == frozenset({CHOSEN_TYPE}) and [e.kind for e in t.effects] == ["copy_spell"]
    deck = deck_of(idx, ["38 Island", "1 Ogre Mirror", "60 Blue Ogre"], commander="Blue Commander")
    g = game(deck)
    g.enter(deck.cid("Ogre Mirror"))
    g.hand = [deck.cid("Blue Ogre")]
    for _ in range(3):
        g.put_land(deck.cid("Island"))
    assert g.cast(deck.cid("Blue Ogre"), 0)
    assert sum(1 for p in g.battlefield if p.cid == deck.cid("Blue Ogre") or (p.token and "ogre" in p.kinds)) == 2


def test_opponents_sacrificing_does_nothing_here(idx):
    pact = model(idx, "Grim Pact")
    assert not pact.triggers and any(n.startswith("no effect in a goldfish") for n in pact.notes)
    assert text_read(pact) == FULL


def test_a_token_only_when_you_control_none(idx):
    deck = deck_of(idx, ["38 Swamp", "1 Snake Charmer", "60 Bear"])
    g = game(deck)
    g.enter(deck.cid("Snake Charmer"))
    g._fire("upkeep", you=True)
    g._fire("upkeep", player=0)
    assert sum(1 for p in g.battlefield if p.token and "snake" in p.kinds) == 1


def test_a_sacrifice_cost_is_paid(idx):
    assert model(idx, "Deadly Dispute").sac_cost == frozenset({"artifact", "creature"})
    s = settings(iterations=500)
    harrow = run(deck_of(idx, ["36 Forest", "30 Harrow", "33 Green Snake"]), s)
    snake = run(deck_of(idx, ["36 Forest", "63 Green Snake"]), s)
    # Harrow trades a land for two untapped basics: one land more each time
    assert harrow["lands"][:, 5].mean() > snake["lands"][:, 5].mean() + 0.5
