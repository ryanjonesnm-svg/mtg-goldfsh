"""Ways to win beyond combat and drains: triggers, poison and proliferate,
milling, "loses the game", alternate wins, finishers, activated abilities
and planeswalkers. No network: the cards are synthetic records with real
oracle wording, on colourless costs so Wastes pay for them."""

import numpy as np
import pytest

from conftest import CARDS, EM, rec, settings
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck
from goldfish.engine import Game, MulliganPolicy, prepare
from goldfish.engine.constants import KILL_ALT_WIN, KILL_DRAIN, KILL_LOSE_EFFECT, KILL_MILL, KILL_POISON, OPPONENT_LIBRARY


def walker(name, oracle, loyalty):
    r = rec(name, f"Legendary Planeswalker {EM} Chandra", "{1}", oracle, 1)
    r["loyalty"] = str(loyalty)
    return r


EXTRA = [
    rec("Sanguine Bond", "Enchantment", "{1}", "Whenever you gain life, target opponent loses that much life.", 1),
    rec("Exquisite Blood", "Enchantment", "{1}", "Whenever an opponent loses life, you gain that much life.", 1),
    rec("Life Spell", "Sorcery", "{1}", "You gain 1 life.", 1),
    rec("Endless Echo", "Enchantment", "{1}", "Whenever you gain life, you gain 1 life.", 1),
    rec("Poison Spell", "Sorcery", "{1}", "Each opponent gets two poison counters.", 1),
    rec("Proliferator", "Enchantment", "{1}", "At the beginning of your end step, proliferate.", 1),
    rec("Contagion Engine", "Artifact", "{1}", "{1}, {T}: Proliferate twice.", 1),
    rec("Decimator Web", "Artifact", "{1}", "{1}, {T}: Target opponent loses 2 life, gets a poison counter, then mills six cards.", 1),
    rec("Ruin Crab", f"Creature {EM} Crab", "{1}", f"Landfall {EM} Whenever a land you control enters, each opponent mills three cards.", 1,
        pt=(0, 3)),
    rec("Traumatize", "Sorcery", "{1}", "Target player mills half their library, rounded down.", 1),
    rec("Phage the Untouchable", f"Legendary Creature {EM} Avatar Minion", "{1}",
        "Deathtouch\nWhen Phage enters, if you didn't cast it from your hand, you lose the game.\n"
        "Whenever Phage deals combat damage to a creature, destroy that creature.\n"
        "Whenever Phage deals combat damage to a player, that player loses the game.", 1, pt=(4, 4), keywords=["Deathtouch"]),
    rec("Lab Man", f"Creature {EM} Human Wizard", "{1}",
        "If you would draw a card while your library has no cards in it, you win the game instead.", 1, pt=(2, 2)),
    rec("Oracle Thing", f"Creature {EM} Merfolk Wizard", "{1}{U}{U}",
        "When this creature enters, look at the top X cards of your library, where X is your devotion to blue. Put up to one of "
        "them on top of your library and the rest on the bottom of your library in a random order. If X is greater than or equal "
        "to the number of cards in your library, you win the game.", 3, "U", "U", pt=(1, 3)),
    rec("Overrun", "Sorcery", "{1}", "Creatures you control get +3/+3 and gain trample until end of turn.", 1),
    rec("Hoof", f"Creature {EM} Beast", "{1}",
        "Haste\nWhen this creature enters, creatures you control gain trample and get +X/+X until end of turn, where X is the "
        "number of creatures you control.", 1, pt=(5, 5), keywords=["Haste"]),
    rec("Exsanguinate", "Sorcery", "{X}{1}", "Each opponent loses X life. You gain life equal to the life lost this way.", 1),
    walker("Pinger Walker", "+1: This planeswalker deals 2 damage to each opponent.\n−7: Target player loses the game.", 4),
    rec("Grafted Plate", f"Artifact {EM} Equipment", "{1}", "Equipped creature gets +2/+2 and has infect.\nEquip {1}", 1),
    rec("Sword Thing", f"Artifact {EM} Equipment", "{1}",
        "Equipped creature gets +2/+2.\nWhenever equipped creature deals combat damage to a player, this Equipment deals 2 damage to "
        "any target and you draw a card.\nEquip {1}", 1),
    rec("Attack Caller", f"Creature {EM} Human", "{1}",
        "Whenever this creature attacks, create two 1/1 white Soldier creature tokens that are tapped and attacking.", 1, pt=(1, 1)),
    rec("Approach Spell", "Sorcery", "{1}",
        "If this spell was cast from your hand and you've cast another spell named Approach Spell this game, you win the game. "
        "Otherwise, put Approach Spell into its owner's library seventh from the top and you gain 7 life.", 1),
    rec("Reactor", "Artifact", "{1}", "Indestructible\nAt the beginning of your upkeep, you may put a charge counter on this artifact.\n"
        "When this artifact has twenty or more charge counters on it, you win the game.", 1),
    rec("Helix Thing", "Enchantment", "{1}", "{X}: Put X tower counters on this enchantment.\nAt the beginning of your upkeep, if "
        "there are 100 or more tower counters on this enchantment, you win the game.", 1),
    rec("Ascendancy", "Enchantment", "{1}",
        "{1}: Put a +1/+1 counter on target creature you control.\nWhenever one or more +1/+1 counters are put on a creature you "
        "control, put that many growth counters on this enchantment.\nAt the beginning of your upkeep, if this enchantment has "
        "twenty or more growth counters on it, you win the game.", 1),
    rec("Fang Thing", f"Legendary Creature {EM} Human Warrior", "{1}",
        "Deathtouch\nWhenever a creature you control with deathtouch deals combat damage to a player, that player gets two poison "
        "counters.", 1, pt=(1, 1), keywords=["Deathtouch"]),
    rec("Vortex", "Enchantment", "{1}", "At the beginning of each player's upkeep, this enchantment deals 2 damage to that player.", 1),
    rec("Card Taxer", "Enchantment", "{1}", "Whenever an opponent draws a card, this enchantment deals 1 damage to that player.", 1),
    rec("Assassin Maker", "Sorcery", "{1}",
        'Create a 1/1 black Assassin creature token with "Whenever this creature deals combat damage to a player, that player loses '
        'the game."', 1),
    rec("Maze Land", f"Land {EM} Gate", oracle="{T}: Add {C}.\n{3}, {T}, Return this land to its owner's hand: Search your library "
        "for a Gate card, put it onto the battlefield, then shuffle. Then if you control ten or more Gates with different names, "
        "you win the game.", produced="C"),
    rec("Ring Thing", "Legendary Artifact", "{1}",
        "At the beginning of your upkeep, you lose 1 life for each burden counter on this artifact.\n"
        "{T}: Put a burden counter on this artifact, then draw a card for each burden counter on this artifact.", 1),
    rec("Herd Draw", "Sorcery", "{1}", "Draw a card for each creature you control.", 1),
    rec("Exile Drain", "Enchantment", "{1}", "{1}: Each opponent loses 1 life for each card exiled with this enchantment.", 1),
    rec("Torment Spell", "Sorcery", "{X}{1}", "Repeat the following process X times. Each opponent loses 3 life unless that "
        "player sacrifices a nonland permanent of their choice or discards a card.", 1),
    rec("Tendrils Spell", "Sorcery", "{1}", "Target player loses 2 life and you gain 2 life.\nStorm", 1, keywords=["Storm"]),
    rec("Shot Spell", "Instant", "{1}", "This spell deals 1 damage to any target.\nStorm", 1, keywords=["Storm"]),
    rec("Dark Lord", f"Creature {EM} Zombie", "{1}", "Other black creatures you control get +1/+1.", 1, pt=(2, 2)),
]


@pytest.fixture(scope="module")
def wr_index():
    return CardIndex(CARDS + EXTRA)


def make(index, cards, commander="Colourless Boss", lands="40 Wastes"):
    lines = ["Commander", f"1 {commander}", "Deck", lands, *[f"1 {c}" for c in cards]]
    lines.append(f"{99 - 40 - len(cards)} Divination")  # never castable off Wastes
    return build_deck("\n".join(lines), index, name="wr", commander_names=[commander])


def model(index, name):
    deck = make(index, [name])
    return deck.cards[deck.cid(name)]


def game(deck, **kw):
    s = settings(keep_lands=[(0, 7)], horizon=12, screw_turn=1, flood_turn=1, **kw)
    g = Game(prepare(deck, s), s, MulliganPolicy(s), np.random.default_rng(0))
    g.opening_hand()
    g.hand = []
    g.command_zone = []
    g.turn = 1
    return g


def next_turn(g):
    g.turn += 1
    g._untap_step()


def lands(g, deck, n):
    for _ in range(n):
        g.put_land(deck.cid("Wastes"))


def kinds(card):
    return [(t.event, [e.kind for e in t.effects]) for t in card.triggers]


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def test_poison_proliferate_mill_and_losing_are_read(wr_index):
    assert [(e.kind, e.n) for e in model(wr_index, "Poison Spell").effects] == [("poison_each", 2)]
    assert kinds(model(wr_index, "Proliferator")) == [("end", ["proliferate"])]
    engine = model(wr_index, "Contagion Engine").activated[0]
    assert engine.tap and engine.cost.generic == 1 and [(e.kind, e.n) for e in engine.effects] == [("proliferate", 2)]
    # one subject, several things: "loses 2 life, gets a poison counter, then mills six cards"
    web = model(wr_index, "Decimator Web").activated[0]
    assert [(e.kind, e.n) for e in web.effects] == [("damage_one", 2), ("poison_one", 1), ("mill_one", 6)]
    assert kinds(model(wr_index, "Ruin Crab")) == [("enters", ["mill_each"])]
    assert model(wr_index, "Traumatize").effects[0].count == "half_library"
    phage = model(wr_index, "Phage the Untouchable")  # its text calls it "Phage"
    damage = [t for t in phage.triggers if t.event == "combat_damage"]
    assert [(e.kind, e.that) for e in damage[0].effects] == [("lose_game", True)]


def test_static_and_entering_wins_are_read(wr_index):
    assert model(wr_index, "Lab Man").draw_win
    oracle = model(wr_index, "Oracle Thing").effects
    assert [(e.kind, e.condition.kind) for e in oracle] == [("win_game", "devotion_library")]
    approach = model(wr_index, "Approach Spell")
    assert [e.kind for e in approach.effects] == ["approach"]
    maze = model(wr_index, "Maze Land")
    assert maze.activated and maze.activated[0].bounce and maze.activated[0].effects[0].kind == "win_game"


def test_finishers_planeswalkers_and_tokens_are_read(wr_index):
    assert model(wr_index, "Overrun").finisher and model(wr_index, "Hoof").finisher
    assert model(wr_index, "Exsanguinate").finisher
    pw = model(wr_index, "Pinger Walker")
    assert pw.loyalty == 4 and sorted(a.loyalty for a in pw.activated) == [-7, 1]
    token = model(wr_index, "Assassin Maker").effects[0]
    assert token.kind == "tokens" and token.lethal
    fang = model(wr_index, "Fang Thing").triggers[0]
    assert fang.requires == frozenset({"kw:deathtouch"})


def test_for_each_amounts_are_counts_never_the_printed_number(wr_index):
    ring = model(wr_index, "Ring Thing")
    assert [(e.kind, e.count) for e in ring.triggers[0].effects] == [("lose_life", "counters_self:burden")]
    assert [(e.kind, e.count) for e in ring.activated[0].effects] == [("counters_self", ""), ("draw", "counters_self:burden")]
    assert [(e.kind, e.count) for e in model(wr_index, "Herd Draw").effects] == [("draw", "control:creature")]
    drain = model(wr_index, "Exile Drain")  # nothing the engine can count: left out, and said so
    assert not drain.activated and any("for each card exiled" in n for n in drain.notes)


def test_a_choice_to_avoid_it_is_not_read_as_certain(wr_index):
    torment = model(wr_index, "Torment Spell")
    assert not torment.effects and any("unless" in n for n in torment.notes)


def test_storm_and_colour_bonuses_are_read(wr_index):
    tendrils = model(wr_index, "Tendrils Spell")
    assert [e.kind for e in tendrils.effects] == ["damage_one", "gain_life"] and "storm" in tendrils.behaviour
    shot = model(wr_index, "Shot Spell")  # damage to any target, but storm: a way to win, not removal held back
    assert shot.role != "removal" and [e.kind for e in shot.effects] == ["damage_one"]
    lord = model(wr_index, "Dark Lord")  # "black" is a colour, matched against the creatures' colours
    (bonus,) = lord.boosts
    assert bonus.subtypes == frozenset({"black"}) and "other black creatures you control get +1/+1" in lord.behaviour


# ---------------------------------------------------------------------------
# Triggers and loops
# ---------------------------------------------------------------------------

def test_sanguine_bond_and_exquisite_blood_kill_from_one_life_gain(wr_index):
    deck = make(wr_index, ["Sanguine Bond", "Exquisite Blood", "Life Spell"])
    g = game(deck)
    g.enter(deck.cid("Sanguine Bond"))
    g.enter(deck.cid("Exquisite Blood"))
    g.resolve(deck.cid("Life Spell"))
    assert g.kill_turn == g.turn and g.kill_how == KILL_DRAIN


def test_a_loop_that_never_kills_stops(wr_index):
    deck = make(wr_index, ["Endless Echo", "Life Spell"])
    g = game(deck)
    g.enter(deck.cid("Endless Echo"))
    g.resolve(deck.cid("Life Spell"))
    assert not g.kill_turn and g.trigger_budget == 0 and 40 < g.life < 40 + 4000


def test_poison_and_proliferate_finish_an_opponent(wr_index):
    deck = make(wr_index, ["Poison Spell", "Proliferator"])
    g = game(deck)
    g.enter(deck.cid("Proliferator"))
    for _ in range(4):
        g.resolve(deck.cid("Poison Spell"))  # 8 poison each
    g._end_step()  # 9
    assert not g.kill_turn
    next_turn(g)
    g._end_step()  # 10
    assert g.kill_turn == g.turn and g.kill_how == KILL_POISON


def test_proliferate_grows_counters_too(wr_index):
    deck = make(wr_index, ["Contagion Engine", "Bear", "Reactor"])
    g = game(deck)
    lands(g, deck, 1)
    bear = g.enter(deck.cid("Bear"))
    bear.counters = 1
    reactor = g.enter(deck.cid("Reactor"))
    reactor.add_named("charge", 3)
    g.enter(deck.cid("Contagion Engine"))
    g._activate_abilities()
    assert bear.counters == 3 and reactor.named_count("charge") == 5


def test_landfall_mill_and_the_opponents_draw_out(wr_index):
    deck = make(wr_index, ["Ruin Crab", "Traumatize"])
    g = game(deck)
    g.enter(deck.cid("Ruin Crab"))
    lands(g, deck, 2)
    assert all(o.library == OPPONENT_LIBRARY - 6 for o in g.opponents)
    for o in g.opponents:
        o.library = 1
    g._opponent_turns()
    assert not g.kill_turn and all(o.library == 0 for o in g.opponents)
    g._opponent_turns()
    assert g.kill_turn == g.turn and g.kill_how == KILL_MILL


def test_each_player_upkeep_and_opponent_draw_triggers(wr_index):
    deck = make(wr_index, ["Vortex", "Card Taxer"])
    g = game(deck)
    g.enter(deck.cid("Vortex"))
    g.enter(deck.cid("Card Taxer"))
    g._upkeep_step()
    assert g.life == 38  # your upkeep: "that player" is you
    g._opponent_turns()
    assert all(o.life == 40 - 2 - 1 for o in g.opponents)


def test_combat_damage_triggers_lose_the_game_and_poison(wr_index):
    deck = make(wr_index, ["Phage the Untouchable", "Fang Thing"])
    g = game(deck)
    g.enter(deck.cid("Phage the Untouchable"))
    next_turn(g)
    g._combat_step()
    assert sum(1 for o in g.opponents if o.out_by == KILL_LOSE_EFFECT) == 1
    deck = make(wr_index, ["Fang Thing"])
    g = game(deck)
    g.enter(deck.cid("Fang Thing"))
    next_turn(g)
    g._combat_step()
    assert sorted(o.poison for o in g.opponents) == [0, 0, 2]  # it has deathtouch, so its own trigger counts it


def test_tokens_tapped_and_attacking_join_the_attack(wr_index):
    deck = make(wr_index, ["Attack Caller"])
    g = game(deck)
    g.enter(deck.cid("Attack Caller"))
    next_turn(g)
    g._combat_step()
    assert sorted(o.life for o in g.opponents) == [37, 40, 40]  # 1 + two 1/1 tokens


def test_an_assassin_token_makes_a_player_lose(wr_index):
    deck = make(wr_index, ["Assassin Maker"])
    g = game(deck)
    g.resolve(deck.cid("Assassin Maker"))
    next_turn(g)
    g._combat_step()
    assert sum(1 for o in g.opponents if o.out_by == KILL_LOSE_EFFECT) == 1


def test_equipment_with_infect_and_a_sword_trigger(wr_index):
    deck = make(wr_index, ["Grafted Plate", "Sword Thing", "Bear"])
    g = game(deck)
    lands(g, deck, 1)
    g.enter(deck.cid("Bear"))
    g.enter(deck.cid("Grafted Plate"))
    next_turn(g)
    g._combat_step()
    assert max(o.poison for o in g.opponents) == 4  # 2 + 2, as poison
    deck = make(wr_index, ["Sword Thing", "Bear"])
    g = game(deck)
    lands(g, deck, 1)
    g.enter(deck.cid("Bear"))
    g.enter(deck.cid("Sword Thing"))
    next_turn(g)
    hand = len(g.hand)
    g._combat_step()
    assert sorted(o.life for o in g.opponents) == [34, 40, 40] and len(g.hand) == hand + 1  # 4 combat + 2 from the trigger


def test_the_ring_draws_one_more_each_time(wr_index):
    deck = make(wr_index, ["Ring Thing"])
    g = game(deck)
    ring = g.enter(deck.cid("Ring Thing"))
    hand = len(g.hand)
    g._activate_abilities()
    assert ring.named_count("burden") == 1 and len(g.hand) == hand + 1
    next_turn(g)
    g._upkeep_step()
    assert g.life == 39  # one burden counter
    g._activate_abilities()
    assert ring.named_count("burden") == 2 and len(g.hand) == hand + 3


def test_storm_copies_count_the_spells_cast_before_it(wr_index):
    deck = make(wr_index, ["Tendrils Spell"])
    g = game(deck)
    cid = deck.cid("Tendrils Spell")
    lands(g, deck, 1)
    g.hand = [cid]
    g.casts_this_turn = 2  # two spells already cast this turn
    assert g.cast(cid, 0)
    assert sum(40 - o.life for o in g.opponents) == 6 and g.life == 46  # the spell and two copies


# ---------------------------------------------------------------------------
# Alternate wins
# ---------------------------------------------------------------------------

def test_laboratory_maniac_wins_on_an_empty_library(wr_index):
    deck = make(wr_index, ["Lab Man"])
    g = game(deck)
    g.enter(deck.cid("Lab Man"))
    g.library = []
    g.draw(1)
    assert g.kill_turn == g.turn and g.kill_how == KILL_ALT_WIN


def test_oracle_wins_when_devotion_covers_the_library(wr_index):
    deck = make(wr_index, ["Oracle Thing"])
    g = game(deck)
    g.resolve(deck.cid("Oracle Thing"))
    assert not g.kill_turn  # devotion 2 against a full library
    g.battlefield = []
    g.library = g.library[:2]
    g.resolve(deck.cid("Oracle Thing"))
    assert g.kill_turn and g.kill_how == KILL_ALT_WIN


def test_approach_goes_seventh_from_the_top_then_wins(wr_index):
    deck = make(wr_index, ["Approach Spell"])
    g = game(deck)
    cid = deck.cid("Approach Spell")
    lands(g, deck, 1)
    g.hand = [cid]
    assert g.cast(cid, 0)
    assert g.library[-7] == cid and cid not in g.graveyard and g.life == 47 and not g.kill_turn
    g.library.remove(cid)
    g.hand = [cid]
    next_turn(g)
    assert g.cast(cid, 0)
    assert g.kill_turn and g.kill_how == KILL_ALT_WIN


def test_counter_wins(wr_index):
    deck = make(wr_index, ["Reactor"])
    g = game(deck)
    reactor = g.enter(deck.cid("Reactor"))
    reactor.add_named("charge", 19)
    g._upkeep_step()
    assert g.kill_turn and g.kill_how == KILL_ALT_WIN
    deck = make(wr_index, ["Helix Thing"])
    g = game(deck)
    helix = g.enter(deck.cid("Helix Thing"))
    lands(g, deck, 5)
    g._activate_abilities()
    assert helix.named_count("tower") == 5  # X is all the mana left


def test_growth_counters_follow_plus_one_counters(wr_index):
    deck = make(wr_index, ["Ascendancy", "Bear"])
    g = game(deck)
    g.enter(deck.cid("Bear"))
    asc = g.enter(deck.cid("Ascendancy"))
    lands(g, deck, 3)
    g._activate_abilities()
    assert asc.named_count("growth") == 3  # three activations, one counter each


# ---------------------------------------------------------------------------
# Finishers and planeswalkers
# ---------------------------------------------------------------------------

def test_overrun_waits_for_the_turn_it_kills(wr_index):
    deck = make(wr_index, ["Overrun", "Bear"])
    g = game(deck)
    overrun = deck.cid("Overrun")
    g.hand = [overrun]
    lands(g, deck, 1)
    g.enter(deck.cid("Bear"))
    next_turn(g)
    srcs, _ = g.pool()
    assert g._candidates(srcs) == []  # 2 + 3 = 5 damage knocks nobody out
    g.opponents[0].life = 5
    assert [c[1] for c in g._candidates(srcs)] == [overrun]
    g.main_phase()
    g._combat_step()
    assert not g.opponents[0].alive


def test_exsanguinate_waits_and_then_pays_all_its_mana_for_x(wr_index):
    deck = make(wr_index, ["Exsanguinate"])
    g = game(deck)
    ex = deck.cid("Exsanguinate")
    g.hand = [ex]
    lands(g, deck, 6)
    srcs, _ = g.pool()
    assert g._candidates(srcs) == []  # X = 5 kills nobody at 40
    for o in g.opponents:
        o.life = 5
    g.main_phase()
    assert g.kill_turn and g.kill_how == KILL_DRAIN and g.spent_this_turn == 6  # X = 5


def test_a_planeswalker_uses_its_plus_ability_each_turn(wr_index):
    deck = make(wr_index, ["Pinger Walker"])
    g = game(deck)
    pw = g.enter(deck.cid("Pinger Walker"))
    g._loyalty_step()
    assert pw.loyalty == 5 and all(o.life == 38 for o in g.opponents)
    pw.loyalty = 7
    next_turn(g)
    g._loyalty_step()  # the -7 makes a player lose: it comes first
    assert pw not in g.battlefield and sum(1 for o in g.opponents if o.out_by == KILL_LOSE_EFFECT) == 1
