"""Labels, colour names and caveats used in the deck check's findings and text."""

from __future__ import annotations

from goldfish.cards import roles
from goldfish.mana.colours import B, C, G, R, U, W

COLOUR_BITS6 = (W, U, B, R, G, C)
BASIC_FOR = {W: "Plains", U: "Island", B: "Swamp", R: "Mountain", G: "Forest", C: "Wastes"}
COLOUR_NAME = {W: "white", U: "blue", B: "black", R: "red", G: "green", C: "colourless"}
LETTER = {W: "W", U: "U", B: "B", R: "R", G: "G", C: "C"}
SEVERITY_ORDER = {"problem": 0, "warning": 1, "info": 2, "ok": 3}

ROLE_LABEL = {
    roles.LAND: "lands", roles.MDFC_LAND: "modal double faced lands", roles.MANA_ROCK: "mana rocks", roles.MANA_DORK: "mana dorks",
    roles.LAND_RAMP: "land ramp", roles.RAMP: "other ramp", roles.RITUAL: "rituals", roles.CARD_DRAW: "card draw", roles.TUTOR: "tutors",
    roles.REMOVAL: "removal and interaction", roles.THREAT: "threats", roles.PAYOFF: "payoffs", roles.OTHER: "other spells",
    roles.UNCASTABLE: "uncastable", roles.UNMATCHED: "unmatched placeholders",
}

def coverage_caveat(tr: dict) -> str | None:
    """A caveat when some of the deck's card text is not modelled, or None."""
    left = tr["partial"] + tr["none"]
    if not left:
        return None
    named = ", ".join(tr["none_names"][:8]) + (" and others" if len(tr["none_names"]) > 8 else "")
    return (f"{left} of {tr['cards']} non-basic cards are not fully modelled: {tr['none']} have their text ignored and are cast "
            f"as generic stand-ins" + (f" ({named})" if named else "") + f", and {tr['partial']} are read in part. Results lean "
            "on those stand-ins; the card fidelity section says what each card leaves out.")


CAVEATS = [
    "A goldfish has no opponent. Removal, counterspells and other interaction are held and never cast, so the check can "
    "show what they cost your plan (stuck cards, slower milestones) but never what they are worth in a real game.",
    "Experiments swap in plain test cards (a basic land, a 2 mana colourless rock, a 3 mana spell, a 3 mana draw two) so "
    "that the change being measured is clear. A real card you would add may be better or worse.",
    "Thresholds such as the 2 point minimum effect are judgement calls, shown next to each finding.",
]
