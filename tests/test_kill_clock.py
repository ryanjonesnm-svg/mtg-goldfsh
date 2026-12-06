"""The kill clock: creature stats, damage and token effects read from card
text, combat with nobody blocking, commander damage, poison, drains,
alternate wins and the graveyard. No network."""

import numpy as np
import pytest

from conftest import CARDS, EM, rec, settings
from goldfish import engine
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck
from goldfish.engine import Game, MulliganPolicy, prepare
from goldfish.engine.constants import KILL_ALT_WIN, KILL_COMBAT, KILL_COMMANDER, KILL_DRAIN, KILL_POISON

EXTRA = [
    rec("Hasty Goblin", f"Creature {EM} Goblin", "{1}", "Haste", 1, pt=(2, 1), keywords=["Haste"]),
    rec("Big Commander", f"Legendary Creature {EM} Giant", "{1}", "", 1, pt=(7, 7)),
    rec("Infect Rat", f"Creature {EM} Phyrexian Rat", "{1}", "Infect", 1, pt=(2, 2), keywords=["Infect"]),
    rec("Toxic Mite", f"Creature {EM} Phyrexian Mite", "{1}", "Toxic 2", 1, pt=(1, 1), keywords=["Toxic"]),
    rec("Double Striker", f"Creature {EM} Human Knight", "{1}", "Double strike", 1, pt=(2, 2), keywords=["Double strike"]),
    rec("Lifelinker", f"Creature {EM} Cat", "{1}", "Lifelink", 1, pt=(3, 3), keywords=["Lifelink"]),
    rec("Wall", f"Creature {EM} Wall", "{1}", "Defender", 1, pt=(0, 5), keywords=["Defender"]),
    rec("Drain Spell", "Sorcery", "{1}", "Each opponent loses 3 life and you gain 3 life.", 1),
    rec("Burn Spell", "Instant", "{1}", "Burn Spell deals 4 damage to target player or planeswalker.", 1),
    rec("Bolt", "Instant", "{1}", "Bolt deals 3 damage to any target.", 1),
    rec("Token Maker", "Sorcery", "{1}", "Create two 1/1 white Soldier creature tokens.", 1),
    rec("Anthem", "Enchantment", "{1}", "Creatures you control get +1/+1.", 1),
    rec("Soldier Lord", f"Creature {EM} Human Soldier", "{1}", "Other Soldiers you control get +1/+1.", 1, pt=(1, 1)),
    rec("Sword", f"Artifact {EM} Equipment", "{1}", "Equipped creature gets +2/+2.\nEquip {1}", 1),
    rec("Felidar", f"Creature {EM} Cat Beast", "{1}", "At the beginning of your upkeep, if you have 40 or more life, you win the game.", 1, pt=(1, 1)),
    rec("Maze Thing", "Enchantment", "{1}", "At the beginning of your upkeep, if you control ten or more Gates with different names, you win the game.", 1),
    rec("Aria Thing", "Enchantment", "{1}",
        "At the beginning of your upkeep, put a +1/+1 counter on each creature you control if you control a creature with power 5 or "
        "greater. Then you gain 10 life if you control a creature with power 10 or greater. Then you win the game if you control a "
        "creature with power 20 or greater.", 1),
    rec("Upkeep Pinger", "Enchantment", "{1}", "At the beginning of your upkeep, each opponent loses 1 life.", 1),
    rec("Haste Lord", "Enchantment", "{1}", "Creatures you control have haste.", 1),
    rec("Counter Bear", f"Creature {EM} Bear", "{1}", "This creature enters with three +1/+1 counters on it.", 1, pt=(0, 0)),
    rec("Star Beast", f"Creature {EM} Beast", "{1}", "Star Beast's power and toughness are each equal to the number of lands you control.", 1, pt=("*", "*")),
    rec("Mystery Beast", f"Creature {EM} Beast", "{1}", "Mystery Beast's power is equal to something odd.", 1, pt=("*", "1")),
    rec("Might Aura", f"Enchantment {EM} Aura", "{1}", "Enchant creature\nEnchanted creature gets +3/+0.", 1),
]


@pytest.fixture(scope="module")
def kc_index():
    return CardIndex(CARDS + EXTRA)


def make(kc_index, cards, commander="Colourless Boss", lands="40 Wastes"):
    lines = ["Commander", f"1 {commander}", "Deck", lands, *[f"1 {c}" for c in cards]]
    lines.append(f"{99 - 40 - len(cards)} Divination")  # never castable off Wastes
    return build_deck("\n".join(lines), kc_index, name="kc", commander_names=[commander])


def model(kc_index, name):
    deck = make(kc_index, [name])
    return deck.cards[deck.cid(name)]


def game(deck, **kw):
    s = settings(keep_lands=[(0, 7)], horizon=12, screw_turn=1, flood_turn=1, **kw)
    g = Game(prepare(deck, s), s, MulliganPolicy(s), np.random.default_rng(0))
    g.opening_hand()
    g.hand = []
    g.turn = 1
    return g


def next_turn(g):
    g.turn += 1
    g._untap_step()


def lives(g):
    return sorted(o.life for o in g.opponents)


# ---------------------------------------------------------------------------
# Reading the cards
# ---------------------------------------------------------------------------

def test_a_vanilla_creature_stays_tier_1_but_shows_how_it_attacks(kc_index):
    goblin = model(kc_index, "Hasty Goblin")
    assert goblin.tier == 1 and goblin.body.power == 2 and goblin.body.haste
    assert goblin.behaviour == "generic 1-drop (threat): attacks as a 2/1 haste; other card text ignored"


def test_burn_at_a_player_is_cast_but_burn_at_any_target_is_held(kc_index):
    burn = model(kc_index, "Burn Spell")
    assert burn.role != "removal" and [(e.kind, e.n) for e in burn.effects] == [("damage_one", 4)]
    assert model(kc_index, "Bolt").role == "removal"


def test_damage_life_and_token_effects(kc_index):
    drain = model(kc_index, "Drain Spell")
    assert [(e.kind, e.n) for e in drain.effects] == [("damage_each", 3), ("gain_life", 3)] and drain.tier == 2
    tokens = model(kc_index, "Token Maker").effects[0]
    assert (tokens.kind, tokens.n, tokens.power, tokens.types) == ("tokens", 2, 1, frozenset({"soldier", "white", "monocolored"}))
    pinger = model(kc_index, "Upkeep Pinger").triggers[0]
    assert (pinger.event, pinger.whose, pinger.effects[0].kind) == ("upkeep", "you", "damage_each")


def test_boosts_counters_and_power_rules(kc_index):
    assert model(kc_index, "Anthem").boosts[0].scope == "all"
    lord = model(kc_index, "Soldier Lord").boosts[0]
    assert (lord.scope, lord.subtypes, lord.power) == ("others", frozenset({"soldier"}), 1)
    sword = model(kc_index, "Sword").boosts[0]
    assert sword.scope == "equipped" and sword.equip.raw == "{1}" and sword.power == 2
    assert model(kc_index, "Counter Bear").body.etb_counters == 3
    assert model(kc_index, "Star Beast").body.power_rule == "lands"
    mystery = model(kc_index, "Mystery Beast")
    assert mystery.body.power is None and any("counted as 0" in n for n in mystery.notes)
    aura = model(kc_index, "Might Aura")
    assert aura.needs_creature and aura.boosts[0].scope == "enchanted"
    assert model(kc_index, "Haste Lord").grants_haste


def _win(card):
    """(event, condition kind, n) of a card's "you win the game" trigger."""
    for t in card.triggers:
        for e in t.effects:
            if e.kind == "win_game":
                return t.event, e.condition.kind, e.condition.n
    return None


def test_alternate_wins_are_read_with_their_conditions(kc_index):
    assert _win(model(kc_index, "Felidar")) == ("upkeep", "life", 40)
    maze = model(kc_index, "Maze Thing")
    assert _win(maze) == ("upkeep", "control", 10)
    assert maze.triggers[0].effects[0].condition.distinct  # "with different names"
    # each sentence keeps its own condition (Mayael's Aria: counters at power 5, life at 10, the win at 20)
    aria = model(kc_index, "Aria Thing").triggers[0].effects
    assert [(e.kind, e.condition.n) for e in aria] == [("plus_counters", 5), ("gain_life", 10), ("win_game", 20)]


# ---------------------------------------------------------------------------
# Combat
# ---------------------------------------------------------------------------

def test_a_new_creature_waits_a_turn_and_then_hits_one_opponent(kc_index):
    deck = make(kc_index, ["Bear"])
    g = game(deck)
    g.enter(deck.cid("Bear"))
    g._combat_step()
    assert lives(g) == [40, 40, 40]
    next_turn(g)
    g._combat_step()
    assert lives(g) == [38, 40, 40]


def test_haste_attacks_at_once_and_attackers_focus_one_opponent(kc_index):
    deck = make(kc_index, ["Hasty Goblin", "Double Striker"])
    g = game(deck)
    g.enter(deck.cid("Hasty Goblin"))
    g._combat_step()
    assert lives(g) == [38, 40, 40]
    next_turn(g)
    g.enter(deck.cid("Double Striker"))
    next_turn(g)
    g._combat_step()
    assert lives(g) == [32, 40, 40]  # 2 + 2 twice, all at the opponent closest to losing


def test_haste_from_another_card(kc_index):
    deck = make(kc_index, ["Haste Lord", "Bear"])
    g = game(deck)
    g.enter(deck.cid("Bear"))
    g.enter(deck.cid("Haste Lord"))
    g._combat_step()
    assert lives(g) == [38, 40, 40]


def test_defenders_and_zero_power_do_not_attack(kc_index):
    deck = make(kc_index, ["Wall"])
    g = game(deck)
    g.enter(deck.cid("Wall"))
    next_turn(g)
    g._combat_step()
    assert lives(g) == [40, 40, 40]


def test_commander_damage_knocks_out_at_21(kc_index):
    deck = make(kc_index, [], commander="Big Commander")
    g = game(deck)
    g.command_zone.remove(deck.cid("Big Commander"))
    g.enter(deck.cid("Big Commander"))
    for _ in range(3):
        next_turn(g)
        g._combat_step()
    out = [o for o in g.opponents if not o.alive]
    assert len(out) == 1 and out[0].out_by == KILL_COMMANDER and out[0].life == 19


def test_infect_and_toxic_give_poison(kc_index):
    deck = make(kc_index, ["Infect Rat", "Toxic Mite"])
    g = game(deck)
    g.enter(deck.cid("Infect Rat"))
    g.enter(deck.cid("Toxic Mite"))
    next_turn(g)
    g._combat_step()
    poisoned = max(g.opponents, key=lambda o: o.poison)
    assert poisoned.poison == 4 and poisoned.life == 39  # 2 infect, 2 toxic, 1 damage from the Mite
    for _ in range(2):
        next_turn(g)
        g._combat_step()
    assert poisoned.out_by == KILL_POISON


def test_lifelink_gains_life(kc_index):
    deck = make(kc_index, ["Lifelinker"])
    g = game(deck)
    g.enter(deck.cid("Lifelinker"))
    next_turn(g)
    g._combat_step()
    assert g.life == 43


def test_anthems_lords_and_tokens(kc_index):
    deck = make(kc_index, ["Anthem", "Soldier Lord", "Token Maker"])
    g = game(deck)
    g.enter(deck.cid("Soldier Lord"))
    g.resolve(deck.cid("Token Maker"))
    g.enter(deck.cid("Anthem"))
    assert deck.cid("Token Maker") in g.graveyard  # a sorcery goes to the graveyard
    next_turn(g)
    g._combat_step()
    # lord 1 + anthem 1 = 2; two Soldier tokens 1 + lord 1 + anthem 1 = 3 each
    assert lives(g) == [32, 40, 40]


def test_counters_and_star_power(kc_index):
    deck = make(kc_index, ["Counter Bear", "Star Beast"])
    g = game(deck)
    for _ in range(3):
        g.put_land(deck.cid("Wastes"))
    g.enter(deck.cid("Counter Bear"))
    g.enter(deck.cid("Star Beast"))
    next_turn(g)
    g._combat_step()
    assert lives(g) == [34, 40, 40]  # 3 counters + 3 lands


def test_equipment_is_paid_for_with_leftover_mana(kc_index):
    deck = make(kc_index, ["Sword", "Bear"])
    g = game(deck)
    g.enter(deck.cid("Bear"))
    g.enter(deck.cid("Sword"))
    next_turn(g)
    g._combat_step()
    assert lives(g) == [38, 40, 40]  # no mana for the equip cost
    next_turn(g)
    g.put_land(deck.cid("Wastes"))
    g._combat_step()
    assert lives(g) == [34, 40, 40]  # equipped: 2 + 2


def test_an_aura_goes_on_a_creature_and_needs_one_to_be_cast(kc_index):
    deck = make(kc_index, ["Might Aura", "Bear"])
    g = game(deck)
    g.command_zone = []
    aura = deck.cid("Might Aura")
    g.hand = [aura]
    g.put_land(deck.cid("Wastes"))
    srcs, _ = g.pool()
    assert g._candidates(srcs) == []  # no creature to enchant
    g.enter(deck.cid("Bear"))
    assert [c[1] for c in g._candidates(srcs)] == [aura]
    g.enter(aura)
    next_turn(g)
    g._combat_step()
    assert lives(g) == [35, 40, 40]


# ---------------------------------------------------------------------------
# Drains, burn, alternate wins and the kill turn
# ---------------------------------------------------------------------------

def test_drain_and_burn(kc_index):
    deck = make(kc_index, ["Drain Spell", "Burn Spell"])
    g = game(deck)
    g.resolve(deck.cid("Drain Spell"))
    assert lives(g) == [37, 37, 37] and g.life == 43
    g.resolve(deck.cid("Burn Spell"))
    assert lives(g) == [33, 37, 37]


def test_upkeep_drain_and_an_alternate_win(kc_index):
    deck = make(kc_index, ["Upkeep Pinger", "Felidar"])
    g = game(deck)
    g.enter(deck.cid("Upkeep Pinger"))
    g._upkeep_step()
    assert lives(g) == [39, 39, 39] and not g.kill_turn
    g.enter(deck.cid("Felidar"))
    next_turn(g)
    g._upkeep_step()
    assert g.kill_turn == g.turn and g.kill_how == KILL_ALT_WIN


def test_the_kill_turn_is_when_the_last_opponent_goes_out(kc_index):
    deck = make(kc_index, [])
    g = game(deck)
    for o in g.opponents:
        o.life = 2
    g.damage_one(2)
    g.damage_one(2)
    assert not g.kill_turn
    g.damage_each(5)
    assert g.kill_turn == g.turn and g.kill_how == KILL_DRAIN


def test_discards_go_to_the_graveyard(kc_index):
    deck = make(kc_index, [])
    g = game(deck)
    g.hand = [deck.cid("Divination")] * 9
    g._cleanup_step()
    assert len(g.hand) == 7 and g.graveyard == [deck.cid("Divination")] * 2


# ---------------------------------------------------------------------------
# Whole games
# ---------------------------------------------------------------------------

def _run(deck, **kw):
    s = settings(iterations=400, seed=5, **kw)
    s.milestones = []
    s.validate()
    return engine.run([prepare(deck, s)], s, s.seed, s.iterations, 1)[0]


def test_a_creature_deck_kills_within_the_horizon_by_combat(kc_index):
    lines = ["Commander", "1 Colourless Boss", "Deck", "38 Wastes", "61 Bear"]
    deck = build_deck("\n".join(lines), kc_index, name="bears", commander_names=["Colourless Boss"])
    res = _run(deck)
    killed = res["kill"] > 0
    assert killed.mean() > 0.5
    assert set(res["kill_how"][killed]) <= {KILL_COMBAT, KILL_COMMANDER}
    assert (np.diff(res["opp_life_lost"].astype(int), axis=1) >= 0).all()  # life lost only goes up
    assert (res["opp_out"][killed, -1] == 3).all()
    duel = _run(deck, game="two_player")
    assert (duel["kill"][duel["kill"] > 0]).mean() < res["kill"][killed].mean()  # one opponent dies sooner


def test_a_deck_with_no_way_to_deal_damage_never_kills(kc_index):
    lines = ["Commander", "1 Colourless Boss", "Deck", "40 Wastes", "59 Divination"]
    deck = build_deck("\n".join(lines), kc_index, name="none", commander_names=["Colourless Boss"])
    res = _run(deck)
    assert (res["opp_life_lost"][:, -1] <= 3 * 11).all()  # only the 1/1 commander ever attacks
