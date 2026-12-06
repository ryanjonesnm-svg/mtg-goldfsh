"""The deck check's thresholds (judgement calls, stated in every report)."""

from __future__ import annotations

from goldfish.cards import roles

# Heuristics. Each one is printed in the report next to what it drives.
MEANINGFUL_PP = 2.0  # an experiment counts when it moves an on-track rate by at least this many points and clears its 95% interval
COLOUR_SCREW_WATCH_PCT = 5.0  # colour screw in more games than this (up to the focus turn) triggers the colour experiment
EMPTY_HAND_WATCH_PCT = 10.0  # turns 2 to focus stalled with no spells in hand, above this share, trigger the card draw experiment
LAND_STEPS = (-2, -1, 1, 2)
ROLE_SWAP_N = {roles.REMOVAL: 3, roles.TUTOR: 2}
MAX_EXPERIMENT_GAMES = 10_000  # experiments reuse the base run's first games; at the default 10000 they match the headline numbers exactly
