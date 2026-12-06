"""The goldfish engine: mulligans, the turn loop and the Monte Carlo runner.

Cards are integer ids (cid) into the deck's card table. Library order comes
from a numpy permutation of library slots, seeded per game with (seed, game
index), so results do not depend on how games are split across processes,
and two decks laid out over the same slots are shuffled identically.

    runner.py              run(): seeded games across processes, which end when the run does
    results.py             the per game result arrays
    prepared.py            a deck prepared for the hot loop
    mulligan.py            the London mulligan policy
    game.py                Game: its state and the turn loop
    library.py             shuffling, the opening hand, drawing and searching
    lands.py               choosing and playing lands
    mana_pool.py           the mana sources this turn and what each makes given the board, mana from
                           the hand (Simian Spirit Guide), altars, Chrome Mox's imprint
    alt_costs.py           delve, convoke, improvise and affinity paying part of a cost
    casting.py             paying for and casting spells (storm copies, X finishers)
    card_flow.py           draws, discards, wheels, scry, digging, and playing cards from exile,
                           the top of the library or the graveyard
    cycling.py             cycling and landcycling from hand
    resolution.py          resolving spells, permanents entering, searches, mana and optional costs
    events.py              the trigger queue: events, matching triggers, resolving effects
    doubling.py            how many times a trigger fires, and how many tokens an effect makes
    copies.py              copies of the spell being cast and of triggers, token copies, clones, the legend rule
    counters.py            putting counters (with Hardened Scales and Doubling Season), entering counters,
                           riot, evolve, doubling counters
    graveyard.py           returns from the graveyard, milling yourself, Entomb, casting from the graveyard
                           (flashback, escape) and graveyard abilities (unearth, embalm)
    conditions.py          checking conditions and working out counted amounts
    kill_effects.py        effects toward winning: damage, poison, proliferate, mill, wins, tokens, pumps
    finishers.py           holding pumps and X spells for the turn they knock someone out
    abilities.py           activated and loyalty abilities, and when to use them
    zones.py               the graveyard, discarding, leaving the battlefield
    combat.py              power, toughness, haste, equipment (Skullclamp on a token) and attacking
                           (nobody blocks)
    kill_clock.py          opponents, life and the kill turn
    opponent_turns.py      the opponents' turns: their upkeep, draw and end step
    opponents.py           one opponent: life, poison, commander damage and library
    milestone_tracking.py  the turn each milestone is first reached
    combo_ready.py         whether a combo milestone can go off now
    turn_diagnostics.py    why a turn stalled, and colour screw
    script_api.py          what Tier 3 card scripts may call
    permanent.py           a permanent on the battlefield
    constants.py           cast priorities, role order, stall and kill codes, the board limit"""

from goldfish.engine.constants import (
    KILL_LABELS,
    ROLE_INDEX,
    ROLES,
    STALL_COLOUR,
    STALL_EMPTY,
    STALL_EXPENSIVE,
    STALL_HELD,
    STALL_LABELS,
    STALL_NONE,
)
from goldfish.engine.game import Game
from goldfish.engine.mulligan import MulliganPolicy, load_custom_keep
from goldfish.engine.prepared import Prepared, find_cid, prepare
from goldfish.engine.results import allocate_results
from goldfish.engine.runner import load_card_scripts, run

__all__ = [
    "Game", "KILL_LABELS", "MulliganPolicy", "Prepared", "ROLES", "ROLE_INDEX", "STALL_COLOUR", "STALL_EMPTY", "STALL_EXPENSIVE",
    "STALL_HELD", "STALL_LABELS", "STALL_NONE", "allocate_results", "find_cid", "load_card_scripts", "load_custom_keep",
    "prepare", "run",
]
