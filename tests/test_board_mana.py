"""Mana that depends on the board: rocks that do not untap, conditional and
counted abilities, mana spent only on some spells, and what other permanents
change (Chromatic Lantern, Urborg, Wild Growth, Mana Reflection)."""

import numpy as np
import pytest

from conftest import CARDS, EM, rec, settings
from goldfish.cards import build_card_model
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck
from goldfish.engine import Game, MulliganPolicy, prepare
from goldfish.mana.colours import WUBRG, B, C, G, U
from goldfish.mana.cost import parse_cost
from goldfish.mana.payment import can_cast, potential_mana

BOARD = [
    rec("Forest", f"Basic Land {EM} Forest", oracle="({T}: Add {G}.)", identity="G", produced="G"),
    rec("Mana Vault", "Artifact", "{1}", "This artifact doesn't untap during your untap step.\nAt the beginning of your upkeep, you may "
        "pay {4}. If you do, untap this artifact.\nAt the beginning of your draw step, if this artifact is tapped, it deals 1 damage "
        "to you.\n{T}: Add {C}{C}{C}.", 1),
    rec("Temple of the False God", "Land", oracle="{T}: Add {C}{C}. Activate only if you control five or more lands.", produced="C"),
    rec("Tainted Wood", "Land", oracle="{T}: Add {C}.\n{T}: Add {B} or {G}. Activate only if you control a Swamp.", identity="BG",
        produced="BCG"),
    rec("Mox Opal", "Legendary Artifact", "{0}", f"Metalcraft {EM} {{T}}: Add one mana of any color. Activate only if you control "
        "three or more artifacts.", 0, produced="WUBRG"),
    rec("Gaea's Cradle", "Legendary Land", oracle="{T}: Add {G} for each creature you control.", identity="G", produced="G"),
    rec("Elvish Archdruid", f"Creature {EM} Elf Druid", "{1}{G}{G}", "Other Elf creatures you control get +1/+1.\n{T}: Add {G} for "
        "each Elf you control.", 3, "G", "G", "G", pt=(2, 2)),
    rec("Llanowar Elves", f"Creature {EM} Elf Druid", "{G}", "{T}: Add {G}.", 1, "G", "G", "G", pt=(1, 1)),
    rec("Bloom Tender", f"Creature {EM} Elf Druid", "{1}{G}", f"Vivid {EM} {{T}}: For each color among permanents you control, add "
        "one mana of that color.", 2, "G", "G", "WUBRG", pt=(1, 1)),
    rec("Chromatic Lantern", "Artifact", "{3}", "Lands you control have \"{T}: Add one mana of any color.\"\n{T}: Add one mana of any "
        "color.", 3, produced="WUBRG"),
    rec("Urborg, Tomb of Yawgmoth", "Legendary Land", oracle="Each land is a Swamp in addition to its other land types.", produced="B"),
    rec("Forsaken Monument", "Legendary Artifact", "{5}", "Colorless creatures you control get +2/+2.\nWhenever you tap a permanent "
        "for {C}, add an additional {C}.\nWhenever you cast a colorless spell, you gain 2 life.", 5),
    rec("Sol Ring", "Artifact", "{1}", "{T}: Add {C}{C}.", 1, produced="C"),
    rec("Wild Growth", f"Enchantment {EM} Aura", "{G}", "Enchant land\nWhenever enchanted land is tapped for mana, its controller "
        "adds an additional {G}.", 1, "G", "G"),
    rec("Utopia Sprawl", f"Enchantment {EM} Aura", "{G}", "Enchant Forest\nAs this Aura enters, choose a color.\nWhenever enchanted "
        "Forest is tapped for mana, its controller adds an additional one mana of the chosen color.", 1, "G", "G"),
    rec("Mana Reflection", "Enchantment", "{4}{G}{G}", "If you tap a permanent for mana, it produces twice as much of that mana "
        "instead.", 6, "G", "G"),
    rec("Cavern of Souls", "Land", oracle="As this land enters, choose a creature type.\n{T}: Add {C}.\n{T}: Add one mana of any "
        "color. Spend this mana only to cast a creature spell of the chosen type, and that spell can't be countered.",
        produced="CWUBRG"),
    rec("Blue Elf", f"Creature {EM} Elf", "{U}", "", 1, "U", "U", pt=(1, 1)),
    rec("Blue Idea", "Sorcery", "{U}", "Draw a card.", 1, "U", "U"),
    rec("Reflecting Pool", "Land", oracle="{T}: Add one mana of any type that a land you control could produce.", produced="WUBRG"),
    rec("Grim Monolith", "Artifact", "{2}", "This artifact doesn't untap during your untap step.\n{T}: Add {C}{C}{C}.\n{4}: Untap "
        "this artifact.", 2),
    rec("Basalt Rock", "Artifact", "{2}", "{T}: Add {C}{C}{C}.", 2),
    rec("Big Idol", "Artifact", "{6}", "", 6),
    rec("Mountain", f"Basic Land {EM} Mountain", oracle="({T}: Add {R}.)", identity="R", produced="R"),
    rec("Rugged Prairie", "Land", oracle="{T}: Add {C}.\n{R/W}, {T}: Add {R}{R}, {R}{W}, or {W}{W}.", identity="RW", produced="CRW"),
    rec("Cabal Coffers", "Land", oracle="{2}, {T}: Add {B} for each Swamp you control.", identity="B", produced="B"),
    rec("Nykthos, Shrine to Nyx", "Legendary Land", oracle="{T}: Add {C}.\n{2}, {T}: Choose a color. Add an amount of mana of that "
        "color equal to your devotion to that color.", produced="CWUBRG"),
    rec("Ink Shade", f"Creature {EM} Shade", "{B}{B}", "", 2, "B", "B", pt=(2, 2)),
    rec("Fabled Passage", "Land", oracle="{T}, Sacrifice this land: Search your library for a basic land card, put it onto the "
        "battlefield tapped, then shuffle. Then if you control four or more lands, untap that land."),
    rec("Urza's Tower", f"Land {EM} Urza's Tower", oracle="{T}: Add {C}. If you control an Urza's Mine and an Urza's Power-Plant, "
        "add {C}{C}{C} instead.", produced="C"),
    rec("Urza's Mine", f"Land {EM} Urza's Mine", oracle="{T}: Add {C}. If you control an Urza's Power-Plant and an Urza's Tower, "
        "add {C}{C} instead.", produced="C"),
    rec("Urza's Power Plant", f"Land {EM} Urza's Power-Plant", oracle="{T}: Add {C}. If you control an Urza's Mine and an Urza's "
        "Tower, add {C}{C} instead.", produced="C"),
    rec("Ashnod's Altar", "Artifact", "{3}", "Sacrifice a creature: Add {C}{C}.", 3),
    rec("Everflowing Chalice", "Artifact", "{0}", "Multikicker {2} (You may pay an additional {2} any number of times as you cast "
        "this spell.)\nThis artifact enters with a charge counter on it for each time it was kicked.\n{T}: Add {C} for each charge "
        "counter on this artifact.", 0),
    rec("Coldsteel Heart", "Snow Artifact", "{2}", "This artifact enters tapped.\nAs this artifact enters, choose a color.\n{T}: Add "
        "one mana of the chosen color.", 2),
    rec("Thriving Grove", "Land", oracle="This land enters tapped. As it enters, choose a color other than green.\n{T}: Add {G} or "
        "one mana of the chosen color.", identity="G", produced="BGRUW"),
    rec("Golgari Boss", f"Legendary Creature {EM} Elf", "{B}{G}", "", 2, "BG", "BG", pt=(2, 2)),
    rec("Frantic Search", "Instant", "{2}{U}", "Draw two cards, then discard two cards. Untap up to three lands.", 3, "U", "U"),
    rec("Explore", "Sorcery", "{1}{G}", "You may play an additional land this turn.\nDraw a card.", 2, "G", "G"),
    rec("Mystic Sanctuary", f"Land {EM} Island", oracle="({T}: Add {U}.)\nThis land enters tapped unless you control three or more "
        "other Islands.\nWhen this land enters untapped, you may put target instant or sorcery card from your graveyard on top of "
        "your library.", identity="U", produced="U"),
    rec("Elvish Spirit Guide", f"Creature {EM} Elf Spirit", "{2}{G}", "Exile this card from your hand: Add {G}.", 3, "G", "G", "G",
        pt=(2, 2)),
    rec("Chrome Mox", "Artifact", "{0}", f"Imprint {EM} When this artifact enters, you may exile a nonartifact, nonland card from "
        "your hand.\n{T}: Add one mana of any of the exiled card's colors.", 0, produced="WUBRG"),
    rec("Mox Diamond", "Artifact", "{0}", "If Mox Diamond would enter, you may discard a land card instead. If you do, put Mox "
        "Diamond onto the battlefield. If you don't, put it into its owner's graveyard.\n{T}: Add one mana of any color.", 0,
        produced="WUBRG"),
    rec("Gloomlake Verge", "Land", oracle="{T}: Add {U}.\n{T}: Add {B}. Activate only if you control an Island or a Swamp.",
        identity="UB", produced="UB"),
    rec("Crypt Ghast", f"Creature {EM} Spirit", "{3}{B}", "Whenever you tap a Swamp for mana, add an additional {B}.", 4, "B", "B",
        pt=(2, 2)),
    rec("Gold Dragon", f"Creature {EM} Dragon", "{3}{R}{R}", "Flying, haste\nWhenever this creature attacks or becomes the target of "
        "a spell, create a Treasure token.\nTreasures you control have \"Sacrifice this artifact: Add two mana of any one color.\"",
        5, "R", "R", pt=(4, 4)),
]
FIVE = WUBRG


@pytest.fixture(scope="module")
def board_index():
    return CardIndex(CARDS + BOARD)


def model(index, name):
    return build_card_model(index.lookup(name).record, FIVE)


def deck_of(index, lines, commander="Colourless Boss"):
    return build_deck("\n".join(["Commander", f"1 {commander}", "Deck", *lines]), index, name="t", commander_names=[commander])


def game(index, lines, commander="Colourless Boss"):
    deck = deck_of(index, lines, commander)
    s = settings(keep_lands=[(0, 7)], horizon=1, screw_turn=1, flood_turn=1)
    g = Game(prepare(deck, s), s, MulliganPolicy(s), np.random.default_rng(0))
    g.opening_hand()
    g.hand = []
    return g, deck


def mana(g, for_cid=None):
    return potential_mana(g.pool(for_cid=for_cid)[0], g.floating)


def colours(g, for_cid=None):
    m = 0
    for s in g.pool(for_cid=for_cid)[0]:
        m |= s.all_mask
    return m


# --- reading ---------------------------------------------------------------------------


def test_board_mana_is_read(board_index):
    temple = model(board_index, "Temple of the False God").lands[0]
    (t,) = temple.board_mana
    assert temple.mana is None and t.condition.kind == "control" and t.condition.n == 5
    assert not any(n.startswith("land with no") for n in temple.notes)
    (opal,) = model(board_index, "Mox Opal").board_mana
    assert opal.condition.n == 3 and opal.options[0].units == (WUBRG,)
    (cradle,) = model(board_index, "Gaea's Cradle").lands[0].board_mana
    assert cradle.count == "control:creature" and cradle.mask == G
    (cavern,) = model(board_index, "Cavern of Souls").lands[0].board_mana
    assert cavern.spend.types == frozenset({"creature"}) and cavern.spend.allows(frozenset({"creature"}), frozenset({"elf"}), U, "elf")
    assert not cavern.spend.allows(frozenset({"sorcery"}), frozenset(), U, "elf")
    (tender,) = model(board_index, "Bloom Tender").board_mana
    assert tender.colours == "each_among"


def test_statics_are_read(board_index):
    vault = model(board_index, "Mana Vault")
    assert vault.no_untap and vault.tier == 2 and not any(n.startswith("ignored") or "trigger" in n for n in vault.notes)
    lantern = model(board_index, "Chromatic Lantern")
    assert [g.scope for g in lantern.mana_grants] == ["lands"]
    growth = model(board_index, "Wild Growth")
    assert growth.enchant_land == frozenset() and growth.mana_bonuses[0].units == (G,) and growth.role == "ramp"
    assert model(board_index, "Utopia Sprawl").enchant_land == frozenset({"forest"})
    assert model(board_index, "Mana Reflection").mana_bonuses[0].times == 2


# --- the engine ------------------------------------------------------------------------


def test_mana_vault_stays_tapped(board_index):
    g, deck = game(board_index, ["40 Wastes", "10 Mana Vault", "49 Bear"])
    g.enter(deck.cid("Mana Vault"))
    assert g.pay(parse_cost("{3}"))
    g._untap_step()
    assert g.battlefield[0].tapped and mana(g) == 0


def test_a_rock_that_untaps_beats_one_that_does_not(board_index):
    s = settings(iterations=400)
    from goldfish import engine
    vault = deck_of(board_index, ["40 Wastes", "20 Grim Monolith", "39 Big Idol"])
    rock = deck_of(board_index, ["40 Wastes", "20 Basalt Rock", "39 Big Idol"])
    a, b = (engine.run([prepare(d, s)], s, s.seed, s.iterations, 1)[0]["mana"][:, 5].mean() for d in (vault, rock))
    assert a < b - 1


def test_temple_needs_five_lands(board_index):
    g, deck = game(board_index, ["40 Wastes", "10 Temple of the False God", "49 Bear"])
    g.put_land(deck.cid("Temple of the False God"))
    for _ in range(3):
        g.put_land(deck.cid("Wastes"))
    assert mana(g) == 3  # four lands: the Temple makes nothing
    g.put_land(deck.cid("Wastes"))
    assert mana(g) == 6


def test_tainted_land_needs_a_swamp(board_index):
    g, deck = game(board_index, ["40 Wastes", "10 Tainted Wood", "10 Swamp", "39 Bear"])
    g.put_land(deck.cid("Tainted Wood"))
    assert colours(g) == C
    g.put_land(deck.cid("Swamp"))
    assert colours(g) == C | B | G


def test_urzas_tron_makes_seven(board_index):
    g, deck = game(board_index, ["30 Wastes", "1 Urza's Tower", "1 Urza's Mine", "1 Urza's Power Plant", "66 Bear"])
    g.put_land(deck.cid("Urza's Tower"))
    g.put_land(deck.cid("Urza's Mine"))
    assert mana(g) == 2  # no Power-Plant: each makes {C}
    g.put_land(deck.cid("Urza's Power Plant"))
    assert mana(g) == 7


def test_an_altar_sacrifices_tokens_only_when_a_cost_needs_them(board_index):
    g, deck = game(board_index, ["40 Wastes", "1 Ashnod's Altar", "58 Bear"])
    assert "Altar" in deck.cards[deck.cid("Ashnod's Altar")].name and deck.cards[deck.cid("Ashnod's Altar")].mana is None
    g.enter(deck.cid("Ashnod's Altar"))
    bear = g.enter(deck.cid("Bear"))
    g.create_creature_tokens(2, 1)
    g.put_land(deck.cid("Wastes"))
    assert mana(g) == 5  # the land, then two tokens at {C}{C} each; the Bear card is never sacrificed
    assert potential_mana(g.pool(fodder=False)[0], g.floating) == 1  # the turn's "mana available" leaves them out
    assert g.pay(parse_cost("{3}"))
    tokens = [p for p in g.battlefield if p.token]
    assert len(tokens) == 1 and bear in g.battlefield  # the land and one token paid
    assert not g.pay(parse_cost("{3}"))  # one token left: {C}{C}


def test_everflowing_chalice_is_kicked_once(board_index):
    g, deck = game(board_index, ["40 Wastes", "1 Everflowing Chalice", "58 Bear"])
    chalice = deck.cid("Everflowing Chalice")
    assert deck.cards[chalice].cost.min_total == 2 and deck.cards[chalice].mana is None
    g.put_land(deck.cid("Wastes"))
    g.put_land(deck.cid("Wastes"))
    g.hand = [chalice]
    assert g.cast(chalice, 0)
    perm = next(p for p in g.battlefield if p.cid == chalice)
    assert perm.named_count("charge") == 1
    assert mana(g) == 1  # both lands paid for it; the Chalice taps for {C}


def test_chosen_colour_is_the_one_the_deck_wants(board_index):
    g, deck = game(board_index, ["40 Forest", "1 Coldsteel Heart", "1 Thriving Grove", "58 Grizzly Bears"], commander="Golgari Boss")
    g.enter(deck.cid("Coldsteel Heart")).tapped = False
    assert colours(g) == G  # Grizzly Bears ask for green
    g.battlefield.clear()
    g.put_land(deck.cid("Thriving Grove"))
    g.battlefield[-1].tapped = False
    assert colours(g) == G | B  # its own green, or the deck's other colour


def test_a_spirit_guide_is_exiled_from_hand_when_a_spell_needs_it(board_index):
    g, deck = game(board_index, ["40 Forest", "1 Elvish Spirit Guide", "58 Grizzly Bears"], commander="Golgari Boss")
    guide, bears = deck.cid("Elvish Spirit Guide"), deck.cid("Grizzly Bears")
    assert not g.prep.castable[guide]
    g.put_land(deck.cid("Forest"))
    g.hand = [guide, bears]
    assert mana(g) == 2 and potential_mana(g.pool(fodder=False)[0], g.floating) == 1
    assert g.cast(bears, 0)
    assert guide in g.exile and not g.hand


def test_chrome_mox_taps_for_the_colours_of_what_it_exiled(board_index):
    g, deck = game(board_index, ["40 Forest", "1 Chrome Mox", "58 Grizzly Bears"], commander="Golgari Boss")
    mox, bears = deck.cid("Chrome Mox"), deck.cid("Grizzly Bears")
    g.hand = [mox]
    assert not g._candidates(g.pool()[0])  # nothing to exile
    g.hand = [mox, bears]
    assert g.cast(mox, 0)
    assert bears in g.exile and colours(g) == G


def test_mox_diamond_needs_a_land_to_discard(board_index):
    g, deck = game(board_index, ["40 Forest", "1 Mox Diamond", "58 Grizzly Bears"], commander="Golgari Boss")
    diamond, forest = deck.cid("Mox Diamond"), deck.cid("Forest")
    g.hand = [diamond]
    assert not g._candidates(g.pool()[0])
    g.hand = [diamond, forest]
    assert g.cast(diamond, 0)
    assert forest in g.graveyard and mana(g) == 1


def test_frantic_search_untaps_three_lands(board_index):
    g, deck = game(board_index, ["40 Wastes", "1 Frantic Search", "58 Bear"])
    for _ in range(4):
        g.put_land(deck.cid("Wastes"))
    for p in g.battlefield:
        p.tapped = True
    g.resolve(deck.cid("Frantic Search"))
    assert sum(1 for p in g.battlefield if not p.tapped) == 3


def test_explore_gives_another_land_drop(board_index):
    g, deck = game(board_index, ["40 Forest", "1 Explore", "58 Grizzly Bears"], commander="Golgari Boss")
    g.land_drops_left = 0
    g.resolve(deck.cid("Explore"))
    assert g.land_drops_left == 1


def test_mystic_sanctuary_needs_three_other_islands(board_index):
    g, deck = game(board_index, ["40 Island", "1 Mystic Sanctuary", "58 Bear"])
    sanctuary = deck.cid("Mystic Sanctuary")
    assert deck.cards[sanctuary].lands[0].etb == ("min_type", (3, frozenset({"island"})))
    for _ in range(2):
        g.put_land(deck.cid("Island"))
    assert not g._etb_untapped(deck.cards[sanctuary].lands[0])
    g.put_land(deck.cid("Island"))
    assert g._etb_untapped(deck.cards[sanctuary].lands[0])


def test_verge_needs_an_island_or_a_swamp(board_index):
    g, deck = game(board_index, ["40 Wastes", "1 Gloomlake Verge", "10 Swamp", "48 Bear"])
    g.put_land(deck.cid("Gloomlake Verge"))
    assert colours(g) == U
    g.put_land(deck.cid("Swamp"))
    assert colours(g) == U | B


def test_counted_and_board_coloured_mana(board_index):
    g, deck = game(board_index, ["40 Forest", "5 Gaea's Cradle", "5 Elvish Archdruid", "5 Llanowar Elves", "5 Bloom Tender",
                                 "5 Reflecting Pool", "34 Bear"], commander="Colourless Boss")
    g.put_land(deck.cid("Gaea's Cradle"))
    assert mana(g) == 0
    for name in ("Elvish Archdruid", "Llanowar Elves", "Bloom Tender"):
        g.enter(deck.cid(name))
    for p in g.battlefield:
        p.sick = False
    # Cradle: three creatures; Archdruid: three Elves; Llanowar: one; Bloom Tender: green only
    assert mana(g) == 3 + 3 + 1 + 1
    g.put_land(deck.cid("Reflecting Pool"))
    assert mana(g) == 9 and colours(g) == G


def test_lantern_and_urborg_give_lands_colours(board_index):
    g, deck = game(board_index, ["40 Wastes", "5 Chromatic Lantern", "5 Urborg, Tomb of Yawgmoth", "49 Bear"])
    g.put_land(deck.cid("Wastes"))
    g.put_land(deck.cid("Urborg, Tomb of Yawgmoth"))
    assert colours(g) == C | B and mana(g) == 2
    assert can_cast(parse_cost("{B}{B}"), g.pool()[0])
    g.enter(deck.cid("Chromatic Lantern"))
    assert colours(g) == C | WUBRG and mana(g) == 3
    assert can_cast(parse_cost("{W}{U}{G}"), g.pool()[0])


def test_wild_growth_and_mana_reflection(board_index):
    g, deck = game(board_index, ["40 Forest", "5 Wild Growth", "5 Utopia Sprawl", "5 Mana Reflection", "44 Blue Elf"],
                   commander="Colourless Boss")
    g.put_land(deck.cid("Forest"))
    g.put_land(deck.cid("Forest"))
    g.enter(deck.cid("Wild Growth"))
    assert mana(g) == 3
    g.enter(deck.cid("Utopia Sprawl"))  # goes on the other Forest: the chosen colour is the deck's most asked for, blue
    assert g.prep.chosen_colour == U and mana(g) == 4 and colours(g) == G | U
    g.enter(deck.cid("Mana Reflection"))
    assert mana(g) == 6  # each Forest's own mana doubles, the Auras' extra does not


def test_cavern_mana_only_for_the_chosen_type(board_index):
    g, deck = game(board_index, ["40 Wastes", "10 Cavern of Souls", "25 Blue Elf", "24 Blue Idea"])
    g.put_land(deck.cid("Cavern of Souls"))
    elf, idea = deck.cid("Blue Elf"), deck.cid("Blue Idea")
    assert g.prep.chosen_type == "elf"
    assert colours(g) == C and colours(g, elf) == C | WUBRG and colours(g, idea) == C
    g.hand, g.command_zone = [idea, elf], []
    g.land_drops_left = 0
    g.main_phase()
    assert elf in g.cast_set and idea not in g.cast_set


def test_aura_needs_its_land_type(board_index):
    g, deck = game(board_index, ["40 Wastes", "10 Utopia Sprawl", "49 Bear"])
    g.put_land(deck.cid("Wastes"))
    assert g.land_for_aura(deck.cid("Utopia Sprawl")) is None
    g.floating = [G]
    g.hand = [deck.cid("Utopia Sprawl")]
    g.land_drops_left = 0
    g.main_phase()
    assert g.hand == [deck.cid("Utopia Sprawl")]  # no Forest to enchant


def test_mox_opal_needs_metalcraft(board_index):
    g, deck = game(board_index, ["40 Wastes", "10 Mox Opal", "10 Basalt Rock", "39 Bear"])
    g.enter(deck.cid("Mox Opal"))
    g.enter(deck.cid("Basalt Rock"))
    assert colours(g) == C
    g.enter(deck.cid("Basalt Rock"))
    assert colours(g) == C | WUBRG


def test_filter_land_needs_a_coloured_input(board_index):
    g, deck = game(board_index, ["30 Wastes", "10 Plains", "10 Rugged Prairie", "49 Bear"])
    g.put_land(deck.cid("Wastes"))
    g.put_land(deck.cid("Rugged Prairie"))
    assert not can_cast(parse_cost("{R}"), g.pool()[0])  # Wastes makes {C}, which cannot pay {R/W}
    g.battlefield = [p for p in g.battlefield if g.cards[p.cid].name != "Wastes"]
    g.put_land(deck.cid("Plains"))
    assert can_cast(parse_cost("{R}{R}"), g.pool()[0]) and can_cast(parse_cost("{R}{W}"), g.pool()[0])
    assert not can_cast(parse_cost("{R}{R}{R}"), g.pool()[0])
    assert g.pay(parse_cost("{R}{R}")) and all(p.tapped for p in g.battlefield)


def test_cabal_coffers_pays_two_in(board_index):
    g, deck = game(board_index, ["30 Swamp", "10 Cabal Coffers", "59 Bear"])
    g.put_land(deck.cid("Cabal Coffers"))
    for _ in range(3):
        g.put_land(deck.cid("Swamp"))
    # two Swamps pay for the Coffers' three {B}, the third Swamp adds one
    assert mana(g) == 4 and can_cast(parse_cost("{B}{B}{B}{B}"), g.pool()[0])
    assert not can_cast(parse_cost("{B}{B}{B}{B}{B}"), g.pool()[0])
    assert g.pay(parse_cost("{B}{B}{B}{B}")) and all(p.tapped for p in g.battlefield) and g.floating == []


def test_nykthos_adds_devotion(board_index):
    g, deck = game(board_index, ["30 Swamp", "10 Nykthos, Shrine to Nyx", "20 Ink Shade", "39 Bear"])
    g.put_land(deck.cid("Nykthos, Shrine to Nyx"))
    g.put_land(deck.cid("Swamp"))
    g.put_land(deck.cid("Swamp"))
    g.enter(deck.cid("Ink Shade"))
    g.enter(deck.cid("Ink Shade"))
    assert can_cast(parse_cost("{B}{B}{B}{B}"), g.pool()[0]) and not can_cast(parse_cost("{5}"), g.pool()[0])


@pytest.mark.parametrize("lands_before, untapped", [(1, False), (3, True)])
def test_fabled_passage_untaps_with_four_lands(board_index, lands_before, untapped):
    g, deck = game(board_index, ["30 Plains", "10 Fabled Passage", "59 Bear"])
    for _ in range(lands_before):
        g.put_land(deck.cid("Wastes") if deck.cid("Wastes") is not None else deck.cid("Plains"))
    g.put_land(deck.cid("Fabled Passage"))
    fetched = g.battlefield[-1]
    assert g.cards[fetched.cid].name == "Plains" and fetched.tapped is not untapped


def test_text_read_counts_unread_cards(board_index):
    from goldfish.cards.fidelity import FULL, NONE, PARTIAL, text_read
    from goldfish.report.static import static_stats
    assert text_read(model(board_index, "Bear")) == FULL  # a vanilla creature has nothing to read
    assert text_read(model(board_index, "Mana Vault")) == FULL  # its notes are deliberate simplifications
    assert text_read(model(board_index, "Rhystic Study")) in (NONE, PARTIAL)
    deck = deck_of(board_index, ["40 Wastes", "10 Mana Vault", "10 Rhystic Study", "39 Bear"])
    tr = static_stats(deck)["text_read"]
    assert tr["cards"] == 60 and tr["full"] == 50 and "Rhystic Study" in tr["none_names"] + tr["partial_names"]


def test_forsaken_monument_adds_to_colourless_taps(board_index):
    g, deck = game(board_index, ["40 Forest", "1 Forsaken Monument", "1 Sol Ring", "1 Wastes", "57 Bear"])
    g.put_land(deck.cid("Forest"))
    g.put_land(deck.cid("Wastes"))
    g.enter(deck.cid("Sol Ring"))
    assert mana(g) == 4
    g.enter(deck.cid("Forsaken Monument"))
    assert mana(g) == 6  # Sol Ring {C}{C} and Wastes {C} each add one {C}; the Forest does not


def test_crypt_ghast_adds_to_swamps_only(board_index):
    from goldfish.cards.fidelity import FULL, text_read
    ghast = model(board_index, "Crypt Ghast")
    assert [b.land_type for b in ghast.mana_bonuses] == ["swamp"] and text_read(ghast) == FULL
    g, deck = game(board_index, ["40 Swamp", "1 Crypt Ghast", "58 Forest"])
    g.put_land(deck.cid("Swamp"))
    g.put_land(deck.cid("Forest"))
    assert mana(g) == 2
    g.enter(deck.cid("Crypt Ghast"))
    assert mana(g) == 3  # the Swamp makes {B}{B}; the Forest still makes {G}


def test_better_treasures(board_index):
    from goldfish.cards.fidelity import FULL, text_read
    dragon = model(board_index, "Gold Dragon")
    assert dragon.role == "threat" and [g.scope for g in dragon.mana_grants] == ["treasures"]
    (t,) = dragon.triggers
    assert t.event == "attacks" and [e.kind for e in t.effects] == ["treasure"]
    assert text_read(dragon) == FULL
    g, deck = game(board_index, ["40 Wastes", "1 Gold Dragon", "58 Bear"])
    g.create_treasures(1)
    assert mana(g) == 1
    g.enter(deck.cid("Gold Dragon"))
    assert mana(g) == 2
    assert g.pool(keep_treasure=True)[0] == []  # still a Treasure: kept when Treasures are kept


def test_type_words_that_end_in_s():
    from goldfish.cards.text import singular

    assert [singular(w) for w in ("plains", "fungus", "cyclops", "goblins", "elves")] == ["plains", "fungus", "cyclops", "goblin", "elf"]
