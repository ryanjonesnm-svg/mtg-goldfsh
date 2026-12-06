"""Copies and doubling: trigger doublers (Panharmonicon, Echoes of Eternity),
token doublers (Doubling Season), clones, token copies (Kiki-Jiki), the
legend rule, and copies of the spell being cast (Echoes, Ulalek), whose
copies of a permanent spell enter as tokens."""

import numpy as np
import pytest

from conftest import CARDS, EM, rec, settings
from goldfish.cards import build_card_model
from goldfish.data.scryfall import CardIndex
from goldfish.deck import build_deck
from goldfish.engine import Game, MulliganPolicy, prepare
from goldfish.engine.events import Ctx
from goldfish.mana.colours import WUBRG

COPY_CARDS = [
    rec("Panharmonicon", "Artifact", "{4}", "If an artifact or creature entering causes a triggered ability of a permanent you control "
        "to trigger, that ability triggers an additional time.", 4),
    rec("Omen Wall", f"Creature {EM} Wall", "{1}", "Defender\nWhen this creature enters, draw a card.", 1, pt=(0, 4)),
    rec("Doubling Season", "Enchantment", "{4}{G}", "If an effect would create one or more tokens under your control, it creates "
        "twice that many of those tokens instead.\nIf an effect would put one or more counters on a permanent you control, it puts "
        "twice that many of those counters on that permanent instead.", 5, "G", "G"),
    rec("Raise the Guard", "Sorcery", "{1}", "Create two 1/1 white Soldier creature tokens.", 1),
    rec("Clone", f"Creature {EM} Shapeshifter", "{3}", "You may have this creature enter as a copy of any creature on the "
        "battlefield.", 3, pt=(0, 0)),
    rec("Spark Double", f"Creature {EM} Illusion", "{3}", "You may have this creature enter as a copy of a creature or planeswalker "
        "you control, except it enters with an additional +1/+1 counter on it if it's a creature, it enters with an additional "
        "loyalty counter on it if it's a planeswalker, and it isn't legendary.", 3, pt=(0, 0)),
    rec("Old Legend", f"Legendary Creature {EM} Human", "{2}", "", 2, pt=(3, 3)),
    rec("Kiki-Jiki, Mirror Breaker", f"Legendary Creature {EM} Goblin Shaman", "{2}", "Haste\n{T}: Create a token that's a copy of "
        "target nonlegendary creature you control, except it has haste. Sacrifice it at the beginning of the next end step.", 2,
        pt=(2, 2)),
    rec("Ulalek, Fused Atrocity", f"Legendary Creature {EM} Eldrazi", "{4}", "Devoid\nWhenever you cast an Eldrazi spell, you may pay "
        "{C}{C}. If you do, copy all spells you control, then copy all other activated and triggered abilities you control. You may "
        "choose new targets for the copies.", 4, pt=(2, 5)),
    rec("Echoes of Eternity", f"Kindred Enchantment {EM} Eldrazi", "{6}", "If a triggered ability of a colorless spell you control or "
        "another colorless permanent you control triggers, that ability triggers an additional time.\nWhenever you cast a colorless "
        "spell, copy it. You may choose new targets for the copy.", 6),
    rec("Eldrazi Drone", f"Creature {EM} Eldrazi Drone", "{3}", "When this creature enters, draw a card.", 3, pt=(3, 3)),
]


@pytest.fixture(scope="module")
def index():
    return CardIndex(CARDS + COPY_CARDS)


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


def test_doublers_clones_and_copies_are_read(index):
    (pan,) = model(index, "Panharmonicon").trigger_doublers
    assert pan.cause == "enters" and pan.cause_types == frozenset({"artifact", "creature"})
    (season,) = model(index, "Doubling Season").token_doublers
    assert season.times == 2 and not season.types
    assert model(index, "Clone").clone.types == frozenset({"creature"})
    spark = model(index, "Spark Double").clone
    assert spark.nonlegendary and spark.plus_counters == 1
    (ulalek,) = model(index, "Ulalek, Fused Atrocity").triggers
    assert [(e.kind, e.scope) for e in ulalek.effects] == [("optional_cost", "mana"), ("copy_spell", "all"), ("copy_abilities", "")]
    echoes = model(index, "Echoes of Eternity")
    assert echoes.trigger_doublers[0].colorless and echoes.trigger_doublers[0].spells
    assert echoes.triggers[0].effects[0].kind == "copy_spell" and not echoes.notes
    (kiki,) = model(index, "Kiki-Jiki, Mirror Breaker").activated
    (copy,) = kiki.effects
    assert copy.kind == "copy_token" and copy.haste and copy.until == "sacrifice" and "nonlegendary" in copy.types


def test_a_trigger_doubler_doubles_an_entering_ability(index):
    g, deck = game(index, ["60 Wastes", "1 Panharmonicon", "1 Omen Wall", "37 Bear"])
    g.enter(deck.cid("Panharmonicon"))
    g.resolve(deck.cid("Omen Wall"))
    assert len(g.hand) == 2


def test_token_doublers_multiply(index):
    g, deck = game(index, ["60 Wastes", "2 Doubling Season", "1 Raise the Guard", "36 Bear"])
    g.resolve(deck.cid("Raise the Guard"))
    assert sum(1 for p in g.battlefield if p.token) == 2
    g.enter(deck.cid("Doubling Season"))
    g.resolve(deck.cid("Raise the Guard"))
    g.create_treasures(1)
    assert sum(1 for p in g.battlefield if p.token and not p.treasure) == 2 + 4
    assert sum(1 for p in g.battlefield if p.treasure) == 2


def test_a_clone_copies_your_best_creature_and_its_entering(index):
    g, deck = game(index, ["60 Wastes", "1 Omen Wall", "1 Clone", "1 Spark Double", "36 Bear"])
    clone = deck.cid("Clone")
    assert not any(c[1] == clone for c in g._candidates(g.pool()[0]))  # nothing to copy
    g.enter(deck.cid("Omen Wall"))
    g.resolve(clone)
    copy = next(p for p in g.battlefield if p.card == clone)
    assert copy.cid == deck.cid("Omen Wall") and len(g.hand) == 1
    g.leave_battlefield(copy)
    assert clone in g.graveyard  # the card itself, not what it copied
    g.resolve(deck.cid("Spark Double"))
    assert next(p for p in g.battlefield if p.card == deck.cid("Spark Double")).counters == 1


def test_the_legend_rule_keeps_the_card(index):
    g, deck = game(index, ["60 Wastes", "1 Old Legend", "38 Bear"])
    legend = g.enter(deck.cid("Old Legend"))
    g.token_copy(deck.cid("Old Legend"))
    assert [p for p in g.battlefield if p.cid == deck.cid("Old Legend")] == [legend]
    g.token_copy(deck.cid("Old Legend"), nonlegendary=True)
    assert sum(1 for p in g.battlefield if p.cid == deck.cid("Old Legend")) == 2


def test_kiki_jiki_copies_until_the_end_step(index):
    g, deck = game(index, ["60 Wastes", "1 Kiki-Jiki, Mirror Breaker", "1 Omen Wall", "37 Bear"])
    kiki = g.enter(deck.cid("Kiki-Jiki, Mirror Breaker"))
    g.enter(deck.cid("Omen Wall"))
    for e in g.cards[kiki.cid].activated[0].effects:
        g._apply(e, Ctx(kiki))
    token = next(p for p in g.battlefield if p.token)
    assert token.cid == deck.cid("Omen Wall") and not token.sick and len(g.hand) == 1
    g._end_step()
    assert token not in g.battlefield and deck.cid("Omen Wall") not in g.graveyard


def test_ulalek_and_echoes_copy_a_permanent_spell_into_tokens(index):
    g, deck = game(index, ["60 Wastes", "1 Ulalek, Fused Atrocity", "1 Echoes of Eternity", "1 Eldrazi Drone", "36 Bear"])
    for _ in range(5):
        g.put_land(deck.cid("Wastes"))
    g.enter(deck.cid("Ulalek, Fused Atrocity"))
    drone = deck.cid("Eldrazi Drone")
    g.hand = [drone]
    assert g.cast(drone, 0)
    # Ulalek pays {C}{C} once: one copy of the spell, so a token Drone and the Drone; each draws once
    assert sum(1 for p in g.battlefield if p.cid == drone) == 2 and len(g.hand) == 2
    g2, deck2 = game(index, ["60 Wastes", "1 Ulalek, Fused Atrocity", "1 Echoes of Eternity", "1 Eldrazi Drone", "36 Bear"])
    for _ in range(5):
        g2.put_land(deck2.cid("Wastes"))
    g2.enter(deck2.cid("Ulalek, Fused Atrocity"))
    g2.enter(deck2.cid("Echoes of Eternity"))
    g2.hand = [drone]
    assert g2.cast(drone, 0)
    # Echoes copies it (1), Ulalek (twice, as Echoes doubles it) pays once and copies both spells (3):
    # three token Drones and the Drone, each drawing twice as Echoes doubles their entering
    assert sum(1 for p in g2.battlefield if p.cid == drone) == 4 and len(g2.hand) == 8


def test_the_board_stops_at_its_limit_and_the_game_is_marked(index):
    from goldfish.engine.constants import BOARD_CAP

    g, deck = game(index, ["1 Doubling Season", "1 Raise the Guard", "1 Old Legend", "97 Wastes"])
    g.enter(deck.cid("Doubling Season"))
    g.create_creature_tokens(BOARD_CAP, 1)
    assert len(g.battlefield) == BOARD_CAP and g.board_capped
    assert g.token_copy(deck.cid("Old Legend")) is None
    g.create_treasures(3)
    assert len(g.battlefield) == BOARD_CAP


def test_the_report_warns_of_games_at_the_board_limit():
    from goldfish.report.build import board_limit, board_limit_warning

    limit = board_limit({"board_capped": np.array([False, True, False, True])})
    assert limit["games"] == 2 and limit["examples"] == [1, 3]
    w = board_limit_warning(limit, 7)
    assert w["kind"] == "board limit" and "Games 1, 3 " in w["message"] and "seed 7" in w["message"]
    assert board_limit_warning(board_limit({"board_capped": np.zeros(3, dtype=bool)}), 7) is None
