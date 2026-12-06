"""Modal text: "choose one" keeps the mode most useful in a goldfish, "one or
more" keeps every mode, a trigger's modes become that trigger, and a card
whose modes are all removal is still held."""

import pytest

from conftest import CARDS, EM, rec
from goldfish.cards import build_card_model
from goldfish.cards.fidelity import FULL, text_read
from goldfish.data.scryfall import CardIndex
from goldfish.mana.colours import WUBRG

MODE_CARDS = [
    rec("Charm of Fire", "Instant", "{R}{W}", f"Choose one {EM}\n• This spell deals 4 damage to target player or planeswalker.\n"
        "• Permanents you control gain indestructible until end of turn.\n• Target creature gains double strike until end of turn.",
        2, "RW", "RW"),
    rec("Market", "Enchantment", "{2}{B}", f"At the beginning of your first main phase, choose one or more {EM}\n"
        f"• Sell Contraband {EM} Create a Treasure token. You lose 1 life.\n• Buy Information {EM} Draw a card. You lose 2 life.",
        3, "B", "B"),
    rec("Breaker Charm", "Instant", "{G}", f"Choose one {EM}\n• Destroy target artifact.\n• Destroy target enchantment.", 1, "G", "G"),
    rec("Seeker Charm", "Instant", "{G}", f"Choose one {EM}\n• Search your library for a creature card, reveal it, put it into your "
        "hand, then shuffle.\n• Destroy target artifact.", 1, "G", "G"),
    rec("Cat Retreat", "Enchantment", "{3}{W}", f"Landfall {EM} Whenever a land you control enters, choose one {EM}\n• Create a 2/2 "
        "white Cat Beast creature token.\n• Put a +1/+1 counter on each creature you control. Creatures you control gain vigilance "
        "until end of turn.", 4, "W", "W"),
]


@pytest.fixture(scope="module")
def index():
    return CardIndex(CARDS + MODE_CARDS)


def model(index, name):
    return build_card_model(index.lookup(name).record, WUBRG)


def test_choose_one_keeps_the_mode_toward_a_win(index):
    charm = model(index, "Charm of Fire")
    assert [e.kind for e in charm.effects] == ["damage_one"] and not charm.finisher
    assert text_read(charm) == FULL


def test_choose_one_or_more_makes_each_mode_a_trigger(index):
    market = model(index, "Market")
    assert [t.event for t in market.triggers] == ["main", "main"]
    assert [[e.kind for e in t.effects] for t in market.triggers] == [["treasure", "lose_life"], ["draw", "lose_life"]]
    assert text_read(market) == FULL


def test_an_ability_word_before_the_modes(index):
    retreat = model(index, "Cat Retreat")
    (t,) = retreat.triggers
    assert t.event == "enters" and t.filter == frozenset({"land"}) and [e.kind for e in t.effects] == ["tokens"]
    assert text_read(retreat) == FULL


def test_a_charm_of_removal_modes_is_still_held(index):
    assert model(index, "Breaker Charm").role == "removal"


def test_a_useful_mode_beats_removal(index):
    seeker = model(index, "Seeker Charm")
    assert seeker.role == "tutor" and [e.kind for e in seeker.effects] == ["tutor"]
