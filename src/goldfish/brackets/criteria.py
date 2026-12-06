"""Wizards of the Coast's bracket criteria, and the estimate's own settings."""

from __future__ import annotations

BRACKET_NAMES = {1: "Exhibition", 2: "Core", 3: "Upgraded", 4: "Optimized", 5: "cEDH"}
# "Generally, you should expect to be able to play at least N turns before you win or lose." Bracket 5: any turn.
MIN_TURNS = {1: 9, 2: 8, 3: 6, 4: 4}
GAME_CHANGER_LIMIT = {1: 0, 2: 0, 3: 3}  # brackets 4 and 5: no limit
TOO_FAST_PCT = 25.0  # the player's choice: too fast for a bracket when this share of games win by its turn (MIN_TURNS)

CAVEATS = [
    "Wizards says a bracket is about intent, and that one fast game does not move a deck up. The estimate is a floor "
    "from what the tool can see, not a ruling: theme, win conditions and how you play the deck are yours to judge.",
    "A goldfish has no opponents to block, remove or race, so the speed measure is how early the deck can win when "
    "nobody stops it, not when real games end. Real games run longer, so the speed part of the estimate leans toward "
    "a higher bracket.",
    "The kill clock counts combat damage (nobody blocks), commander damage, poison, damage and life loss aimed at "
    "opponents, and the alternate wins the tool can read. Card text it cannot read is listed with each card.",
    "Mass land denial and extra turns are found by matching card text, and every match is listed. Whether extra turns "
    "are chained is intent and is not judged.",
    "Two-card combos come from Commander Spellbook. Wizards' rules name two-card infinite combos, so only combos with "
    "an infinite result count toward the bracket; other combos are listed. Spellbook's own bracket tags are shown as "
    "information.",
    "A combo counts as ready when each piece is where Spellbook says it starts, the card states and prerequisites the "
    "tool can read are met, and the mana to finish it is there. Prerequisites it cannot read are listed with the combo "
    "and assumed met.",
]
