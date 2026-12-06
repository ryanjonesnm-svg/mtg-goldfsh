"""Tier 3 example: Grand Arbiter Augustin IV's cost reduction.

Tier 2 has no way to read "White spells you cast cost {1} less", so without
this script the commander is a generic 4-drop. The reduction only applies to
the generic part of a cost, which is how the rules work.
"""

from goldfish.mana import U, W

CARD = "Grand Arbiter Augustin IV"
DESCRIPTION = "white spells cost {1} less and blue spells cost {1} less (a white and blue spell, {2} less)"


def _reduction(card):
    return (1 if card.colours & W else 0) + (1 if card.colours & U else 0)


def on_resolve(game, cid):
    game.add_cost_reduction(_reduction)
