"""How each goal's advice was worked out, printed with it."""

from __future__ import annotations

from goldfish.advice.thresholds import (
    EARLY_HAND_TURN,
    MAX_IDLE_SWAPS,
    MAX_LOWER_SWAPS,
    MAX_PACKAGE,
    MAX_PLAN_ROUNDS,
    MAX_SPEED_CUTS,
    MIN_DRAWN_PCT,
    MIN_EFFECT_PP,
    MIN_EFFECT_TURNS,
    MIN_POWER_GAIN_TURNS,
    NEAR_LIMIT_SHARE,
    SPEED_MARGIN_PP,
)
from goldfish.brackets.criteria import TOO_FAST_PCT

IDLE_NOTE = (
    f"Up to {MAX_IDLE_SWAPS} spells that sit in hand most often (drawn by the focus turn in at least {MIN_DRAWN_PCT:g}% of "
    "games, not milestone cards, not held interaction, text read in full) are each cut for a blank card of the same mana value. "
    f"Up to {MAX_PACKAGE} whose cut changed nothing measurable are then swapped together and played again: {{styles}}. A card "
    "is never judged by a straight swap for a rock: in a goldfish, more ramp nearly always helps."
)

COMMON = [
    "Each recommendation says what it rests on: Wizards' bracket rules, a measurement (the changed list played over the same "
    "shuffles as yours, game for game, with a 95% interval), the deck check's findings, or a suggestion the tool did not play.",
    f"A measured change counts when it is outside its 95% interval and at least {MIN_EFFECT_PP:g} points of games or "
    f"{MIN_EFFECT_TURNS:g} turns: a stand-in card is not alike in every tie the simulator breaks, so a few games differ even "
    "when a card does nothing.",
    "A goldfish has no opponents, so speed and consistency are measured and interaction is not valued. Real games run longer.",
]

NOTES = {
    "assess": [
        f"Speed is judged against each bracket's turns: too fast for a bracket when the deck wins within them in {TOO_FAST_PCT:g}% "
        f"of games or more; past {NEAR_LIMIT_SHARE:.0%} of that share is the top end of the bracket.",
    ],
    "lower": [
        "The target bracket is the one you aimed for, else the one you picked when the deck plays above it, else one below the "
        "bracket it plays like.",
        "Cuts the bracket rules require come first: Game Changers past the limit (the ones measured to speed the deck most go), "
        "mass land denial in brackets 1 to 3, extra turns in bracket 1, and one piece of each two-card infinite combo in brackets "
        "1 and 2. The commander is never cut.",
        f"Up to {MAX_LOWER_SWAPS} cards are cut one at a time: Game Changers, combo pieces, then the cards in hand by "
        f"T{EARLY_HAND_TURN} most often in the games the deck wins soonest. That ranking only picks what to measure; the "
        "measurement decides.",
        "A cut card's slot gets a plain stand-in of the same job (a 2 mana rock, a draw two, a basic land, or a blank spell of the "
        "same mana value), so each result is the most that cut can slow the deck. A card whose text is only partly read shows "
        "only what the simulator models of it, and is marked so.",
        f"The cut list adds the cards measured to slow the deck most until the measures that are too fast look "
        f"{SPEED_MARGIN_PP:g} points under the limit, then is played as a whole; at most {MAX_PLAN_ROUNDS} lists and "
        f"{MAX_SPEED_CUTS} speed cuts. Your milestone cards are cut only when a rule requires it.",
    ],
    "consistency": [
        "The bracket is the one you aimed for, else the one you picked, else the one it plays like; the advice stays inside it.",
        "Consistency is judged by your milestones: the share of games that reach each one by its target turn (or its average "
        "turn when it has none), not by how soon the deck wins.",
        "Lands, colours, card draw and tutor findings come from the deck check's experiments. Interaction is left out: a goldfish "
        "only sees its cost.",
        IDLE_NOTE.format(styles="once for plain 2 mana rocks and once for plain draw twos, and the one that helps the "
                         "milestones more is recommended"),
    ],
    "power": [
        "The bracket is the one you aimed for (which may be above where the deck plays), else the one you picked, else the one "
        "it plays like.",
        "Power is judged by how soon the deck wins: the average winning turn and the share of games won by the bracket's turn.",
        f"The deck check's experiments are suggested when they bring the average win {MIN_POWER_GAIN_TURNS:g} turns or more "
        "sooner (outside its 95% interval) and inside the land count you want; one that makes a milestone meaningfully less "
        "reliable is shown as a trade-off. Swapping interaction for rocks is left out: a goldfish only sees its cost.",
        IDLE_NOTE.format(styles="for plain 2 mana rocks, judged on how soon the deck wins"),
        "Game Changers (the most played first, by EDHREC rank from Scryfall) and two-card combos one card away (Commander "
        "Spellbook, the most popular first) are listed, not played.",
    ],
}


def method_notes(goal: str) -> list[str]:
    return NOTES[goal] + COMMON
