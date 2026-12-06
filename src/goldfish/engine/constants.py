"""Engine constants: cast priorities, role order and stall codes."""

from __future__ import annotations

from goldfish.cards import roles

PRIO_FREE_RAMP, PRIO_PLAN, PRIO_RAMP, PRIO_DRAW, PRIO_REST = range(5)

# Fixed role order for the per turn "hand by role" array.
ROLES = (
    roles.LAND, roles.MDFC_LAND, roles.MANA_ROCK, roles.MANA_DORK, roles.LAND_RAMP, roles.RAMP, roles.RITUAL, roles.CARD_DRAW,
    roles.TUTOR, roles.REMOVAL, roles.THREAT, roles.PAYOFF, roles.OTHER, roles.UNCASTABLE, roles.UNMATCHED,
)
ROLE_INDEX = {r: i for i, r in enumerate(ROLES)}

# Why a turn passed with no spell cast (the "stall" array). 0 means something was cast.
STALL_NONE, STALL_EMPTY, STALL_HELD, STALL_COLOUR, STALL_EXPENSIVE = range(5)
STALL_LABELS = {
    STALL_EMPTY: "no spells in hand",
    STALL_HELD: "only held cards (interaction, rituals, uncastable)",
    STALL_COLOUR: "missing a colour",
    STALL_EXPENSIVE: "everything cost more than the mana available",
}
# Colour screw attribution: bits W..G and C name a colour whose one extra
# source would have unlocked a stuck spell; SHORT_SEVERAL means one extra
# source of any single colour would not have been enough.
SHORT_SEVERAL = 64

MISSING_CID = -999  # stands in for a milestone card this deck does not have
TREASURE_CID = -1  # a Treasure token on the battlefield
TOKEN_CID = -2  # a creature token on the battlefield

# How the last opponent went out (the "kill_how" array). 0: nobody was killed.
KILL_NONE, KILL_COMBAT, KILL_COMMANDER, KILL_POISON, KILL_DRAIN, KILL_ALT_WIN, KILL_MILL, KILL_LOSE_EFFECT = range(8)
KILL_LABELS = {
    KILL_COMBAT: "combat damage",
    KILL_COMMANDER: "commander damage",
    KILL_POISON: "poison",
    KILL_DRAIN: "damage and life loss from spells and abilities",
    KILL_ALT_WIN: "an alternate win",
    KILL_MILL: "drawing from an empty library (milled out)",
    KILL_LOSE_EFFECT: "a card that makes a player lose the game",
}
POISON_TO_LOSE = 10
COMMANDER_DAMAGE_TO_LOSE = 21
# An opponent's library at the start: 100 cards less the commander and an opening hand of seven.
OPPONENT_LIBRARY = 92
# An opponent's hand, where an effect counts it (Windfall): the opponents of a
# goldfish never cast anything, so they keep a full hand.
OPPONENT_HAND = 7
# Paying life instead of mana (Bolas's Citadel) stops here: a player keeps
# some life against the attacks a goldfish's opponents never make.
LIFE_FLOOR = 10

# Triggers resolved in one turn before the engine stops a loop (Sanguine
# Bond with Exquisite Blood kills three opponents in about 240).
TRIGGER_BUDGET = 3000
# Times a repeatable activated ability is used in one turn, at most.
ABILITY_REPEATS = 20
# Permanents on your battlefield, at most: past this no more tokens are made
# and the game is marked (the report says how many games reached it). A
# board this size has long since killed the table, and the limit keeps a
# loop that makes tokens without end from using all the memory.
BOARD_CAP = 500
