"""The goldfish engine: mulligans, the turn loop and the Monte Carlo runner.

Cards are integer ids (cid) into the deck's card table. Library order comes
from a numpy permutation of library slots, seeded per game with (seed, game
index), so results do not depend on how games are split across processes,
and two decks laid out over the same slots are shuffled identically.

    runner.py              run(): seeded games across processes
    results.py             the per game result arrays
    prepared.py            a deck prepared for the hot loop
    mulligan.py            the London mulligan policy
    game.py                Game: its state and the turn loop
    library.py             shuffling, the opening hand, drawing and searching
    lands.py               choosing and playing lands
    casting.py             paying for and casting spells (storm copies, X finishers)
    resolution.py          resolving spells, permanents entering, card and mana effects
    events.py              the trigger queue: events, matching triggers, resolving effects
    conditions.py          checking conditions and working out counted amounts
    kill_effects.py        effects toward winning: damage, poison, proliferate, mill, wins
    finishers.py           holding pumps and X spells for the turn they knock someone out
    abilities.py           activated and loyalty abilities, and when to use them
    zones.py               the graveyard, discarding, leaving the battlefield
    combat.py              power, haste, equipment and attacking (nobody blocks)
    kill_clock.py          opponents, life and the kill turn
    opponent_turns.py      the opponents' turns: their upkeep, draw and end step
    opponents.py           one opponent: life, poison, commander damage and library
    milestone_tracking.py  the turn each milestone is first reached
    combo_ready.py         whether a combo milestone can go off now
    turn_diagnostics.py    why a turn stalled, and colour screw
    script_api.py          what Tier 3 card scripts may call
    permanent.py           a permanent on the battlefield
    constants.py           cast priorities, role order, stall and kill codes"""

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
