"""The advice's judgement calls, each stated in the report next to what it drives."""

from __future__ import annotations

# A change counts when it is outside its 95% interval and at least this big: a stand-in card is
# not alike in every tie the simulator breaks, so a few games differ even when a card does nothing.
MIN_EFFECT_PP = 0.5
MIN_EFFECT_TURNS = 0.02
SWAP_GAMES = 4000  # games per single card swap (fewer when the check itself plays fewer)
PLAN_GAMES = 10_000  # games for a whole cut list or swap package (fewer when the check plays fewer)
MAX_LOWER_SWAPS = 12  # lowering: cards measured one at a time
MAX_IDLE_SWAPS = 8  # consistency and power: spells that sit in hand, measured one at a time
MAX_PLAN_ROUNDS = 3  # lowering: cut lists played, each adding cards until the target looks met
MAX_SPEED_CUTS = 10  # lowering: cards cut for speed, beyond those the bracket rules require
SPEED_MARGIN_PP = 3.0  # lowering: a cut list aims this many points under the too-fast share, as cuts do not add up exactly
NEAR_LIMIT_SHARE = 0.6  # speed past this share of a bracket's too-fast limit is the top end of that bracket
EARLY_HAND_TURN = 3  # lowering: a card in hand by this turn counts as drawn early, to rank cards by how they link to fast wins
MIN_GROUP_GAMES = 30  # lowering: games needed with and without a card drawn early to rank it that way
MAX_PACKAGE = 5  # consistency and power: cards that do nothing measurable, swapped together
MIN_DRAWN_PCT = 5.0  # consistency and power: a card must be drawn by the focus turn in this share of games to be measured
MAX_ONE_AWAY = 8  # power: two-card combos one card away that are listed
MAX_GAME_CHANGERS_LISTED = 15  # power: Game Changers listed, the most played (EDHREC rank) first
MIN_POWER_GAIN_TURNS = 0.1  # power: a deck check experiment is suggested when the average win comes this much sooner
