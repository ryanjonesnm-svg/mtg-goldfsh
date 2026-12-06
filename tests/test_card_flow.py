"""Card flow: wheels, discarding as a cost, draw X and enters with X counters,
scry and surveil, digging, impulse draws, playing from the top of the library
or the graveyard, a land's own entry, cycling and landcycling, optional
costs ("you may pay {1}. if you do"), and what a draw or discard is about
("that player discards" is not you)."""

import numpy as np
import pytest

from conftest import CARDS, EM, rec, settings
from goldfish.cards import build_card_model
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck
from goldfish.engine import Game, MulliganPolicy, prepare
from goldfish.engine.constants import LIFE_FLOOR
from goldfish.engine.events import Ctx
from goldfish.mana.colours import WUBRG

FLOW = [
    rec("Forest", f"Basic Land {EM} Forest", oracle="({T}: Add {G}.)", identity="G", produced="G"),
    rec("Mountain", f"Basic Land {EM} Mountain", oracle="({T}: Add {R}.)", identity="R", produced="R"),
    rec("Wheel of Fortune", "Sorcery", "{2}{R}", "Each player discards their hand, then draws seven cards.", 3, "R", "R"),
    rec("Windfall", "Sorcery", "{2}{U}", "Each player discards their hand, then draws cards equal to the greatest number of cards "
        "a player discarded this way.", 3, "U", "U"),
    rec("Timetwister", "Sorcery", "{2}{U}", "Each player shuffles their hand and graveyard into their library, then draws seven "
        "cards. (Then put Timetwister into its owner's graveyard.)", 3, "U", "U"),
    rec("Big Score", "Instant", "{3}{R}", "As an additional cost to cast this spell, discard a card.\nDraw two cards and create two "
        "Treasure tokens.", 4, "R", "R"),
    rec("Stroke of Genius", "Instant", "{X}{2}{U}", "Target player draws X cards.", 3, "U", "U"),
    rec("Endless One", f"Creature {EM} Eldrazi Avatar", "{X}", "This creature enters with X +1/+1 counters on it.", 0, pt=(0, 0)),
    rec("Preordain", "Sorcery", "{U}", "Scry 2, then draw a card.", 1, "U", "U"),
    rec("Ponder", "Sorcery", "{U}", "Look at the top three cards of your library, then put them back in any order. You may shuffle."
        "\nDraw a card.", 1, "U", "U"),
    rec("Light Up the Stage", "Sorcery", "{2}{R}", "Spectacle {R} (You may cast this spell for its spectacle cost rather than its "
        "mana cost if an opponent lost life this turn.)\nExile the top two cards of your library. Until the end of your next turn, "
        "you may play those cards.", 3, "R", "R"),
    rec("Impulse", "Instant", "{1}{U}", "Look at the top four cards of your library. Put one of them into your hand and the rest on "
        "the bottom of your library in any order.", 2, "U", "U"),
    rec("Collected Company", "Instant", "{3}{G}", "Look at the top six cards of your library. Put up to two creature cards with mana "
        "value 3 or less from among them onto the battlefield. Put the rest on the bottom of your library in any order.", 4, "G", "G"),
    rec("Courser of Kruphix", f"Enchantment Creature {EM} Centaur", "{1}{G}{G}", "Play with the top card of your library revealed."
        "\nYou may play lands from the top of your library.\nWhenever a land you control enters, you gain 1 life.", 3, "G", "G",
        pt=(2, 4)),
    rec("Bolas's Citadel", "Legendary Artifact", "{3}{B}{B}{B}", "You may look at the top card of your library any time.\nYou may "
        "play lands and cast spells from the top of your library. If you cast a spell this way, pay life equal to its mana value "
        "rather than pay its mana cost.\n{T}, Sacrifice ten nonland permanents: Each opponent loses 10 life.", 6, "B", "B"),
    rec("Crucible of Worlds", "Artifact", "{3}", "You may play lands from your graveyard.", 3),
    rec("Howling Mine", "Artifact", "{2}", "At the beginning of each player's draw step, if this artifact is untapped, that player "
        "draws an additional card.", 2),
    rec("Sign in Blood", "Sorcery", "{B}{B}", "Target player draws two cards and loses 2 life.", 2, "B", "B"),
    rec("Plaguecrafter", f"Creature {EM} Human Shaman", "{2}{B}", "When this creature enters, each player sacrifices a creature or "
        "planeswalker of their choice. Each player who can't discards a card.", 3, "B", "B", pt=(3, 2)),
    rec("Sword of Feast and Famine", f"Artifact {EM} Equipment", "{3}", "Equipped creature gets +2/+2 and has protection from black "
        "and from green.\nWhenever equipped creature deals combat damage to a player, that player discards a card and you untap all "
        "lands you control.\nEquip {2}", 3),
    rec("Temple of Epiphany", "Land", oracle="This land enters tapped.\nWhen this land enters, scry 1.\n{T}: Add {U} or {R}.",
        identity="UR", produced="UR"),
    rec("Sensei's Divining Top", "Artifact", "{1}", "{1}: Look at the top three cards of your library, then put them back in any "
        "order.\n{T}: Draw a card, then put this artifact on top of its owner's library.", 1),
    rec("Big Idol", "Artifact", "{9}", "", 9),
    rec("Ash Barrens", "Land", oracle="{T}: Add {C}.\nBasic landcycling {1} ({1}, Discard this card: Search your library for a "
        "basic land card, reveal it, put it into your hand, then shuffle.)", produced="C"),
    rec("Island Tower", "Land", oracle="This land enters tapped.\n{T}: Add {U}.\nCycling {3} ({3}, Discard this card: Draw a card.)",
        identity="U", produced="U"),
    rec("Sea Drake Lore", "Sorcery", "{4}{U}", "Draw three cards.\nIslandcycling {1} ({1}, Discard this card: Search your library for "
        "an Island card, reveal it, put it into your hand, then shuffle.)", 5, "U", "U"),
    rec("Ridge Overlook", "Land", oracle="When this land enters, sacrifice it. When you do, search your library for a basic Swamp, "
        "Mountain, or Forest card, put it onto the battlefield tapped, then shuffle and you gain 1 life."),
    rec("Veiled Terror", f"Creature {EM} Horror", "{6}{B}{B}{B}", "During your turn, you may play cards exiled with this creature. "
        "If you cast a spell this way, pay life equal to its mana value rather than pay its mana cost.", 9, "B", "B", pt=(9, 9)),
    rec("Bitter Reunion", "Enchantment", "{1}{R}", "When Bitter Reunion enters, you may discard a card. If you do, draw two "
        "cards.\n{1}, Sacrifice Bitter Reunion: Creatures you control gain haste until end of turn.", 2, "R", "R"),
    rec("Springbloom Druid", f"Creature {EM} Elf Druid", "{2}{G}", "When this creature enters, you may sacrifice a land. If you "
        "do, search your library for up to two basic land cards, put them onto the battlefield tapped, then shuffle.", 3, "G", "G",
        pt=(1, 1)),
    rec("Meek Mentor", f"Creature {EM} Human Wizard", "{2}{W}", "Whenever another creature you control with power 2 or less enters, "
        "you may pay {1}. If you do, draw a card.", 3, "W", "W", pt=(2, 2)),
    rec("Cycled Doom", "Instant", "{1}{B}", "Destroy target creature.\nCycling {2} ({2}, Discard this card: Draw a card.)", 2, "B",
        "B"),
]


@pytest.fixture(scope="module")
def flow_index():
    return CardIndex(CARDS + FLOW)


def model(index, name):
    return build_card_model(index.lookup(name).record, WUBRG)


def game(index, lines, commander="Colourless Boss"):
    deck = build_deck("\n".join(["Commander", f"1 {commander}", "Deck", *lines]), index, name="t", commander_names=[commander])
    s = settings(keep_lands=[(0, 7)], horizon=3, screw_turn=1, flood_turn=1)
    g = Game(prepare(deck, s), s, MulliganPolicy(s), np.random.default_rng(0))
    g.opening_hand()
    g.hand, g.library, g.turn = [], [], 1
    g.command_zone = []
    return g, deck


def lands(g, deck, n, name="Wastes"):
    for _ in range(n):
        g.put_land(deck.cid(name))


# --- reading ----------------------------------------------------------------------------


def test_wheels_discard_or_shuffle_before_drawing(flow_index):
    assert [e.kind for e in model(flow_index, "Wheel of Fortune").effects] == ["discard_hand", "opponents_draw", "draw"]
    windfall = model(flow_index, "Windfall").effects
    assert windfall[0].kind == "discard_hand" and windfall[-1].count == "discarded_most"
    assert model(flow_index, "Timetwister").effects[0].scope == "hand_graveyard"


def test_a_discard_or_life_loss_is_yours_only_when_the_text_says_so(flow_index):
    assert not any(e.kind == "discard" for e in model(flow_index, "Plaguecrafter").effects)  # "each player who can't discards"
    sword = model(flow_index, "Sword of Feast and Famine")
    assert not any(e.kind == "discard" for t in sword.triggers for e in t.effects)  # "that player discards"
    assert [e.kind for e in model(flow_index, "Sign in Blood").effects] == ["draw", "lose_life"]  # you chose yourself


def test_library_flow_is_read(flow_index):
    (dig,) = model(flow_index, "Impulse").effects
    assert (dig.kind, dig.n, dig.n_hand, dig.dest, dig.scope) == ("dig", 4, 1, "hand", "bottom")
    (coco,) = model(flow_index, "Collected Company").effects
    assert coco.types == frozenset({"creature"}) and coco.mana_value == 3 and coco.dest == "battlefield" and coco.n_hand == 2
    (stage,) = model(flow_index, "Light Up the Stage").effects
    assert (stage.kind, stage.n, stage.dest) == ("impulse", 2, "next_turn")
    assert [e.kind for e in model(flow_index, "Preordain").effects] == ["scry", "draw"]
    assert model(flow_index, "Ponder").effects[0].scope == "reorder_shuffle"
    assert model(flow_index, "Courser of Kruphix").play_from == frozenset({"top:land"})
    assert model(flow_index, "Bolas's Citadel").play_from == frozenset({"top:land", "top:spell", "top:life"})
    assert model(flow_index, "Temple of Epiphany").lands[0].effects[0].kind == "scry"
    big = model(flow_index, "Big Score")
    assert big.discard_cost == 1 and not any(e.kind == "discard" for e in big.effects)
    assert model(flow_index, "Stroke of Genius").x_sink and model(flow_index, "Endless One").x_sink


# --- the engine ------------------------------------------------------------------------


def test_a_wheel_replaces_the_hand(flow_index):
    g, deck = game(flow_index, ["60 Wastes", "10 Bear", "1 Wheel of Fortune", "1 Windfall", "1 Timetwister", "27 Grizzly Bears"])
    bear = deck.cid("Bear")
    g.library = [deck.cid("Grizzly Bears")] * 30
    g.hand = [bear, bear, bear]
    g.resolve(deck.cid("Wheel of Fortune"))
    assert len(g.hand) == 7 and bear not in g.hand and g.graveyard.count(bear) == 3
    g.hand = [bear, bear]
    g.resolve(deck.cid("Windfall"))  # an opponent holds 7, the most anyone discarded
    assert len(g.hand) == 7 and bear not in g.hand
    g.hand, g.graveyard, g.library = [bear], [bear, bear], [deck.cid("Grizzly Bears")] * 10
    g.resolve(deck.cid("Timetwister"))
    assert len(g.hand) == 7 and len(g.library) == 13 - 7 and g.graveyard == [deck.cid("Timetwister")]


def test_a_discard_cost_needs_another_card_and_discards_the_worst(flow_index):
    g, deck = game(flow_index, ["60 Mountain", "10 Big Idol", "1 Big Score", "28 Bear"])
    lands(g, deck, 4, "Mountain")
    score, idol = deck.cid("Big Score"), deck.cid("Big Idol")
    g.library = [deck.cid("Bear")] * 10
    g.hand = [score]
    assert not any(c[1] == score for c in g._candidates(g.pool()[0]))
    g.hand = [score, idol]
    (cand,) = [c for c in g._candidates(g.pool()[0]) if c[1] == score]
    assert g.cast(score, cand[2], cand[3])
    assert idol in g.graveyard and len(g.hand) == 2 and sum(p.treasure for p in g.battlefield) == 2


def test_x_is_all_the_mana_left_and_goes_last(flow_index):
    g, deck = game(flow_index, ["60 Island", "1 Stroke of Genius", "1 Endless One", "38 Bear"])
    lands(g, deck, 6, "Island")
    stroke, bear = deck.cid("Stroke of Genius"), deck.cid("Bear")
    g.library = [bear] * 10
    g.hand = [stroke, bear]
    assert [c[1] for c in g._candidates(g.pool()[0])] == [bear, stroke]
    assert g.cast(stroke, 0)
    assert len(g.hand) == 1 + 3  # X = 6 - 3
    g2, deck2 = game(flow_index, ["60 Wastes", "1 Endless One", "39 Bear"])
    lands(g2, deck2, 4)
    one = deck2.cid("Endless One")
    g2.hand = [one]
    assert g2.cast(one, 0)
    assert next(p for p in g2.battlefield if p.cid == one).counters == 4


def test_scry_keeps_what_is_wanted_soon(flow_index):
    g, deck = game(flow_index, ["60 Island", "1 Preordain", "39 Bear"])
    lands(g, deck, 7, "Island")
    island, bear = deck.cid("Island"), deck.cid("Bear")
    g.hand = [island]
    g.library = [island, island, bear, island]  # top: island, then bear
    g.resolve(deck.cid("Preordain"))
    assert g.hand == [island, bear]  # the extra land went to the bottom, the bear stayed and was drawn
    assert g.library[:2] == [island, island]


def test_dig_takes_the_best_card(flow_index):
    g, deck = game(flow_index, ["60 Island", "1 Impulse", "1 Collected Company", "10 Grizzly Bears", "10 Big Idol", "17 Bear"])
    island, bear, idol = deck.cid("Island"), deck.cid("Bear"), deck.cid("Big Idol")
    g.library = [bear] * 3 + [idol, island, idol, idol]  # top: idol, idol, island, idol
    g.resolve(deck.cid("Impulse"))
    assert g.hand == [island] and g.library[:3].count(idol) == 3  # no land in hand: the land
    g.library = [island] * 3 + [bear, deck.cid("Grizzly Bears"), idol, island, bear, island]
    g.resolve(deck.cid("Collected Company"))
    on = [p.cid for p in g.battlefield if not p.is_land]
    assert sorted(on) == sorted([bear, deck.cid("Grizzly Bears")])  # creatures of mana value 3 or less


def test_impulse_cards_are_playable_until_the_window_ends(flow_index):
    g, deck = game(flow_index, ["60 Mountain", "1 Light Up the Stage", "39 Bear"])
    mountain, bear = deck.cid("Mountain"), deck.cid("Bear")
    g.library = [bear] * 5 + [bear, mountain]  # top: mountain, then bear
    g.resolve(deck.cid("Light Up the Stage"))
    assert set(g.playable) == {mountain, bear} and g.exile.count(bear) == 1
    assert g.choose_land() == (mountain, 0, "exile")
    g.play_land(*g.choose_land())
    assert any(c[1] == bear and c[3] == "exile" for c in g._candidates(g.pool()[0]))
    g._cleanup_step()  # turn 1: the window runs to the end of turn 2
    assert bear in g.playable
    g.turn = 2
    g._cleanup_step()
    assert not g.playable and bear in g.exile


def test_playing_from_the_top_and_from_the_graveyard(flow_index):
    g, deck = game(flow_index, ["60 Forest", "1 Courser of Kruphix", "1 Crucible of Worlds", "10 Evolving Wilds", "28 Bear"])
    forest = deck.cid("Forest")
    g.enter(deck.cid("Courser of Kruphix"))
    g.hand, g.library = [forest], [forest, forest]
    assert g.choose_land() == (forest, 0, "top")
    g.play_land(*g.choose_land())
    assert g.hand == [forest] and len(g.library) == 1
    g2, deck2 = game(flow_index, ["60 Forest", "1 Crucible of Worlds", "10 Evolving Wilds", "29 Bear"])
    g2.enter(deck2.cid("Crucible of Worlds"))
    wilds = deck2.cid("Evolving Wilds")
    g2.graveyard = [wilds]
    assert g2.choose_land() == (wilds, 0, "graveyard")


def test_bolas_citadel_pays_life_down_to_the_floor(flow_index):
    g, deck = game(flow_index, ["60 Swamp", "1 Bolas's Citadel", "39 Big Idol"])
    g.enter(deck.cid("Bolas's Citadel"))
    idol = deck.cid("Big Idol")
    g.library = [idol, idol]
    (cand,) = [c for c in g._candidates(g.pool()[0]) if c[3] == "top"]  # no mana at all
    assert g.cast(idol, cand[2], "top") and g.life == 40 - 9
    g.life = LIFE_FLOOR + 8
    assert not any(c[3] == "top" for c in g._candidates(g.pool()[0]))


def test_that_player_draws_on_their_own_step(flow_index):
    g, deck = game(flow_index, ["60 Wastes", "1 Howling Mine", "39 Bear"])
    g.enter(deck.cid("Howling Mine"))
    g.library = [deck.cid("Bear")] * 5
    g._upkeep_step()
    assert len(g.hand) == 1
    o = g.opponents[0]
    before = o.library
    g._fire("upkeep", player=o)
    assert o.library == before - 1 and len(g.hand) == 1


def test_a_land_scries_as_it_enters_and_the_top_goes_back(flow_index):
    g, deck = game(flow_index, ["60 Island", "1 Temple of Epiphany", "1 Sensei's Divining Top", "38 Big Idol"])
    lands(g, deck, 3, "Island")
    idol, island = deck.cid("Big Idol"), deck.cid("Island")
    g.library = [island, idol]  # top: an idol nobody can cast soon
    g.put_land(deck.cid("Temple of Epiphany"))
    assert g.library == [idol, island]
    top = g.enter(deck.cid("Sensei's Divining Top"))
    tap = next(a for a in g.cards[top.cid].activated if a.tap)
    for e in tap.effects:
        g._apply(e, Ctx(top))
    assert top not in g.battlefield and g.library[-1] == top.cid and g.hand == [island]


def test_the_second_main_phase_casts_what_combat_brought(flow_index):
    g, deck = game(flow_index, ["60 Wastes", "40 Bear"])
    lands(g, deck, 2)
    bear = deck.cid("Bear")
    g.hand = [bear]
    g._second_main_step()
    assert any(p.cid == bear for p in g.battlefield) and g.combat_done


def test_cycling_is_read_for_spells_and_lands(flow_index):
    barrens = model(flow_index, "Ash Barrens")
    assert barrens.cycling[1] == "basic" and not any("cycling" in n for n in barrens.notes)
    assert model(flow_index, "Island Tower").cycling[1] == ""
    lore = model(flow_index, "Sea Drake Lore")
    assert lore.cycling[1] == "island" and "islandcycling {1}: cycled for an Island" in lore.behaviour
    doom = model(flow_index, "Cycled Doom")
    assert doom.cycling[1] == "" and "since it is never cast" in doom.behaviour


def test_landcycling_finds_the_land_drop(flow_index):
    g, deck = game(flow_index, ["60 Island", "1 Sea Drake Lore", "39 Big Idol"])
    lands(g, deck, 1, "Island")
    island, lore = deck.cid("Island"), deck.cid("Sea Drake Lore")
    g.hand = [lore]
    g.library = [deck.cid("Big Idol"), island, deck.cid("Big Idol")]
    g.land_drops_left = 1
    assert g._landcycle() and g.hand == [island] and lore in g.graveyard
    assert not g._landcycle()  # the hand holds a land now


def test_spares_are_cycled_at_the_end_of_the_turn(flow_index):
    g, deck = game(flow_index, ["60 Swamp", "1 Island Tower", "1 Cycled Doom", "38 Big Idol"])
    lands(g, deck, 6, "Swamp")
    tower, doom, idol = deck.cid("Island Tower"), deck.cid("Cycled Doom"), deck.cid("Big Idol")
    g.library = [idol] * 5
    g.hand = [tower, doom]
    g.land_played = True
    g._cycle_spares()
    assert tower in g.graveyard and doom in g.graveyard and g.hand == [idol, idol]
    g2, deck2 = game(flow_index, ["60 Swamp", "1 Island Tower", "39 Big Idol"])
    lands(g2, deck2, 3, "Swamp")
    tower2 = deck2.cid("Island Tower")
    g2.hand, g2.land_played = [tower2], True
    g2._cycle_spares()
    assert g2.hand == [tower2]  # three lands: it is the next land drop, not spare


def test_optional_costs_are_read_with_what_they_pay_for(flow_index):
    reunion = model(flow_index, "Bitter Reunion").effects
    assert [e.kind for e in reunion] == ["optional_cost", "draw"]
    assert reunion[0].scope == "discard" and reunion[1].condition.kind == "paid"
    druid = model(flow_index, "Springbloom Druid").effects
    assert [e.kind for e in druid] == ["optional_cost", "land_search"] and druid[0].types == frozenset({"land"})
    assert druid[1].condition.kind == "paid"
    (trigger,) = model(flow_index, "Meek Mentor").triggers
    assert trigger.max_power == 2 and trigger.effects[0].cost.raw == "{1}"


def test_an_optional_cost_is_paid_only_when_it_can_be(flow_index):
    g, deck = game(flow_index, ["60 Forest", "1 Bitter Reunion", "1 Springbloom Druid", "38 Bear"])
    bear, forest = deck.cid("Bear"), deck.cid("Forest")
    g.library = [bear] * 5
    g.resolve(deck.cid("Bitter Reunion"))  # an empty hand: nothing to discard, so no draw
    assert g.hand == []
    g.hand = [bear]
    g.resolve(deck.cid("Bitter Reunion"))
    assert g.hand == [bear, bear] and bear in g.graveyard
    lands(g, deck, 2, "Forest")
    g.battlefield[0].tapped = True
    g.library = [forest] * 4
    g.resolve(deck.cid("Springbloom Druid"))
    assert g.lands_on_battlefield() == 3 and forest in g.graveyard


def test_entry_sacrifice_lands_fetch_and_life_payment_needs_the_top(flow_index):
    overlook = model(flow_index, "Ridge Overlook").lands[0]
    assert overlook.fetch is not None and overlook.fetch[0].subtypes == frozenset({"swamp", "mountain", "forest"})
    assert model(flow_index, "Veiled Terror").play_from == frozenset()  # cards it exiled, not the top of the library


def test_a_noncreature_nonland_dig_needs_both(flow_index):
    g, deck = game(flow_index, ["60 Island", "1 Preordain", "39 Bear"])
    both = frozenset({"noncreature", "nonland"})
    assert g._fits(deck.cid("Preordain"), both, -1)
    assert not g._fits(deck.cid("Bear"), both, -1) and not g._fits(deck.cid("Island"), both, -1)
