"""The per game result arrays the runner fills."""

from __future__ import annotations

import numpy as np

from goldfish.engine.constants import ROLES


def allocate_results(n, H, M, C):
    """Raw per game arrays. Turn columns are turn - 1; card columns are card ids.

    stall:      STALL_* code per turn (0: something was cast)
    cscrew:     colour screw mask per turn, any spell in hand (see _colour_screw_mask)
    cscrew_plan: the same, counting only spells the goldfish would cast (not held interaction)
    hand_roles: cards in hand at end of turn, by ROLES index
    seen, cast: first turn each card was in hand (opening hand and command zone
                count as turn 1) and first turn it was cast; 0 means never
    kill:       the turn every opponent was out (the kill clock); 0 means not within the horizon
    kill_how:   KILL_* code for how the last opponent went out
    opp_out:    opponents out by the end of each turn
    opp_life_lost: life the opponents have lost by the end of each turn, all together
    board_capped: the battlefield reached BOARD_CAP permanents, so tokens went unmade
    """
    return {
        "mulligans": np.zeros(n, dtype=np.int8),
        "mana": np.zeros((n, H), dtype=np.int16),
        "lands": np.zeros((n, H), dtype=np.int16),
        "drop": np.zeros((n, H), dtype=bool),
        "cscrew": np.zeros((n, H), dtype=np.uint8),
        "cscrew_plan": np.zeros((n, H), dtype=np.uint8),
        "spent": np.zeros((n, H), dtype=np.int16),
        "stall": np.zeros((n, H), dtype=np.int8),
        "hand_roles": np.zeros((n, H, len(ROLES)), dtype=np.int8),
        "screwed": np.zeros(n, dtype=bool),
        "flooded": np.zeros(n, dtype=bool),
        "milestones": np.zeros((n, M), dtype=np.int16),
        "seen": np.zeros((n, C), dtype=np.int8),
        "cast": np.zeros((n, C), dtype=np.int8),
        "kill": np.zeros(n, dtype=np.int8),
        "kill_how": np.zeros(n, dtype=np.int8),
        "opp_out": np.zeros((n, H), dtype=np.int8),
        "opp_life_lost": np.zeros((n, H), dtype=np.int16),
        "board_capped": np.zeros(n, dtype=bool),
    }
