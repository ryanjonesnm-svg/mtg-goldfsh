"""Colours, mana costs, mana sources and paying costs by exact matching.

    colours.py   colours as bit masks
    cost.py      mana costs: parsing, adding, counting pips
    sources.py   what a mana source can make, and at what cost
    payment.py   can a pool pay a cost: a bipartite matching, never a count of sources"""

from goldfish.mana.colours import WUBRG, B, C, G, R, U, W, letters_of, mask_of
from goldfish.mana.cost import Cost, parse_cost
from goldfish.mana.payment import apply_plan, can_cast, plan_payment, potential_mana
from goldfish.mana.sources import COMPLEX, FIXED, SIMPLE, ManaOption, ManaProfile, make_profile, profile_id, simple_source

__all__ = [
    "B", "C", "COMPLEX", "Cost", "FIXED", "G", "ManaOption", "ManaProfile", "R", "SIMPLE", "U", "W", "WUBRG", "apply_plan",
    "can_cast", "letters_of", "make_profile", "mask_of", "parse_cost", "plan_payment", "potential_mana", "profile_id",
    "simple_source",
]
