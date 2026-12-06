"""Card roles: what the simulated player does with a card."""

from __future__ import annotations

# Roles. HELD roles are never cast in a goldfish.
LAND = "land"
MDFC_LAND = "mdfc_land"
MANA_ROCK = "mana_rock"
MANA_DORK = "mana_dork"
LAND_RAMP = "land_ramp"
RAMP = "ramp"
RITUAL = "ritual"
CARD_DRAW = "card_draw"
TUTOR = "tutor"
REMOVAL = "removal"
THREAT = "threat"
PAYOFF = "payoff"
OTHER = "other"
UNCASTABLE = "uncastable"
UNMATCHED = "unmatched"

RAMP_ROLES = {MANA_ROCK, MANA_DORK, LAND_RAMP, RAMP}
HELD_ROLES = {REMOVAL, RITUAL, UNCASTABLE, UNMATCHED}
OVERRIDABLE_ROLES = {REMOVAL, THREAT, PAYOFF, OTHER, CARD_DRAW, TUTOR}
