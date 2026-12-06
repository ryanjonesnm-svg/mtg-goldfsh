"""The graveyard (goldfish.cards.graveyard, goldfish.engine.graveyard):
returning cards to the hand or the battlefield, reanimation Auras, milling
yourself, and searches that put a card into the graveyard."""

import numpy as np
import pytest

from conftest import CARDS, EM, rec, settings
from goldfish.cards import build_card_model
from goldfish.cards.fidelity import FULL, text_read
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck
from goldfish.engine import Game, MulliganPolicy, prepare
from goldfish.mana.colours import WUBRG

GRAVE_CARDS = [
    rec("Witness", f"Creature {EM} Human Shaman", "{2}", "When this creature enters, you may return target card from your "
        "graveyard to your hand.", 3, pt=(2, 1)),
    rec("Reanimate", "Sorcery", "{1}", "Put target creature card from a graveyard onto the battlefield under your control. You lose "
        "life equal to its mana value.", 1),
    rec("Animate", f"Enchantment {EM} Aura", "{1}{B}", "Enchant creature card in a graveyard\nWhen this Aura enters, if it's on the "
        'battlefield, it loses "enchant creature card in a graveyard" and gains "enchant creature put onto the battlefield with '
        'this Aura." Return enchanted creature card to the battlefield under your control and attach this Aura to it. When this '
        "Aura leaves the battlefield, that creature's controller sacrifices it.\nEnchanted creature gets -1/-0.", 2),
    rec("Entomb", "Instant", "{B}", "Search your library for a card, put that card into your graveyard, then shuffle.", 1),
    rec("Supplier", f"Creature {EM} Zombie", "{B}", "When this creature enters, mill three cards.", 1, pt=(1, 1)),
    rec("Fatty", f"Creature {EM} Dragon", "{8}", "When this creature enters, draw two cards.", 8, pt=(8, 8)),
    rec("Loam", "Sorcery", "{1}{G}", "Return up to three target land cards from your graveyard to your hand.", 2),
    rec("Twice", "Instant", "{1}", "Draw a card.\nFlashback {2}", 2),
    rec("Titan", f"Legendary Creature {EM} Elder Giant", "{2}", "When this creature enters, sacrifice it unless it escaped.\n"
        f"When this creature enters, draw a card.\nEscape{EM}{{3}}, Exile two other cards from your graveyard.", 2, pt=(6, 6)),
    rec("Raider", f"Creature {EM} Zombie", "{3}", "Unearth {1}", 3, pt=(4, 4)),
    rec("Mummy", f"Creature {EM} Zombie", "{2}", "Embalm {2}", 2, pt=(2, 2)),
]


@pytest.fixture(scope="module")
def index():
    return CardIndex(CARDS + GRAVE_CARDS)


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


def test_graveyard_text_is_read(index):
    (witness,) = model(index, "Witness").effects
    assert witness.kind == "regrow" and witness.dest == "hand" and not witness.types
    reanimate = model(index, "Reanimate").effects[0]
    assert reanimate.kind == "regrow" and reanimate.dest == "battlefield" and reanimate.types == frozenset({"creature"})
    animate = model(index, "Animate")
    assert not animate.needs_creature and animate.effects[0].scope == "attach" and text_read(animate) == FULL
    (entomb,) = model(index, "Entomb").effects
    assert entomb.kind == "tutor" and entomb.dest == "graveyard"
    (mill,) = model(index, "Supplier").effects
    assert mill.kind == "mill_self" and mill.n == 3
    (loam,) = model(index, "Loam").effects
    assert loam.n == 3 and loam.types == frozenset({"land"})


def test_reanimate_needs_a_target_and_takes_the_biggest(index):
    g, deck = game(index, ["60 Wastes", "1 Reanimate", "1 Fatty", "36 Bear"])
    g.put_land(deck.cid("Wastes"))
    rean = deck.cid("Reanimate")
    g.hand = [rean]
    assert not any(c == rean for _, c, _, _ in g._candidates(g.pool()[0]))  # nothing to return
    g.graveyard = [deck.cid("Bear"), deck.cid("Fatty")]
    assert any(c == rean for _, c, _, _ in g._candidates(g.pool()[0]))
    hand = len(g.hand)
    assert g.cast(rean, 0)
    assert any(p.cid == deck.cid("Fatty") for p in g.battlefield)
    assert len(g.hand) == hand - 1 + 2  # its "when it enters, draw two" fired
    assert g.graveyard.count(deck.cid("Bear")) == 1


def test_a_reanimation_aura_goes_on_what_it_returns(index):
    g, deck = game(index, ["60 Wastes", "1 Animate", "1 Fatty", "36 Bear"])
    g.graveyard = [deck.cid("Fatty")]
    g.resolve(deck.cid("Animate"))
    fatty = next(p for p in g.battlefield if p.cid == deck.cid("Fatty"))
    aura = next(p for p in g.battlefield if p.cid == deck.cid("Animate"))
    assert aura.attached_to is fatty
    assert g.power_of(fatty) == 7  # an 8/8 with -1/-0, taken once


def test_entomb_takes_a_creature_for_a_reanimator_deck(index):
    g, deck = game(index, ["60 Wastes", "1 Entomb", "1 Reanimate", "1 Fatty", "35 Bear"])
    g.library = [deck.cid("Bear"), deck.cid("Fatty"), deck.cid("Wastes")]
    g.resolve(deck.cid("Entomb"))
    assert deck.cid("Fatty") in g.graveyard


def test_milling_yourself_and_regrowing_lands(index):
    g, deck = game(index, ["60 Wastes", "1 Supplier", "1 Loam", "36 Bear"])
    g.resolve(deck.cid("Supplier"))
    assert g.graveyard.count(deck.cid("Wastes")) == 3 and len(g.library) == 27
    g.resolve(deck.cid("Loam"))
    assert g.hand.count(deck.cid("Wastes")) == 3


def test_flashback_casts_from_the_graveyard_and_exiles(index):
    g, deck = game(index, ["60 Wastes", "1 Twice", "37 Bear"])
    for _ in range(2):
        g.put_land(deck.cid("Wastes"))
    twice = deck.cid("Twice")
    g.graveyard = [twice]
    assert (twice, "graveyard") in g.grave_casts()
    assert any(c == twice and z == "graveyard" for _, c, _, z in g._candidates(g.pool()[0]))
    assert g.cast(twice, 0, "graveyard")
    assert twice not in g.graveyard and twice in g.exile and len(g.hand) == 1


def test_escape_and_sacrifice_unless_it_escaped(index):
    g, deck = game(index, ["60 Wastes", "1 Titan", "37 Bear"])
    for _ in range(3):
        g.put_land(deck.cid("Wastes"))
    titan = deck.cid("Titan")
    g.hand = [titan]
    assert g.cast(titan, 0)
    assert not any(p.cid == titan for p in g.battlefield) and titan in g.graveyard and len(g.hand) == 1  # drew, then went
    for p in g.battlefield:
        p.tapped = False
    g.graveyard += [deck.cid("Bear"), deck.cid("Wastes")]
    assert g.cast(titan, 0, "graveyard")
    assert any(p.cid == titan for p in g.battlefield) and not g.graveyard and len(g.exile) == 2


def test_unearth_and_embalm(index):
    g, deck = game(index, ["60 Wastes", "1 Raider", "1 Mummy", "36 Bear"])
    for _ in range(3):
        g.put_land(deck.cid("Wastes"))
    g.graveyard = [deck.cid("Raider"), deck.cid("Mummy")]
    assert g._graveyard_ability()  # the bigger creature first
    raider = next(p for p in g.battlefield if p.cid == deck.cid("Raider"))
    assert g.can_attack(raider)
    assert g._graveyard_ability()
    assert any(p.cid == deck.cid("Mummy") and p.token for p in g.battlefield) and deck.cid("Mummy") in g.exile
    g._leave_at_end()
    assert raider not in g.battlefield and deck.cid("Raider") in g.exile
