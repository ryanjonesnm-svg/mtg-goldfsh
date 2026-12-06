"""Commander brackets: what a deck's list and its speed say about its bracket.

The criteria are Wizards of the Coast's Commander Brackets (beta), checked on
6 December 2026: the turn expectations and tutor change of 21 October 2025, the
Game Changers list as updated on 9 February 2026, and the definitions in the
original announcement of 11 February 2025. The 30 November 2026 announcement
made no Commander changes.

| Bracket | play at least     | Game Changers | mass land denial | extra turns        | two-card infinite combos |
|---------|-------------------|---------------|------------------|--------------------|--------------------------|
| 1       | nine turns        | none          | no               | none               | no intentional ones      |
| 2       | eight turns       | none          | no               | few, not chained   | no intentional ones      |
| 3       | six turns         | up to three   | no               | few, not chained   | none early in the game   |
| 4       | four turns        | any           | yes              | yes                | yes                      |
| 5       | any turn          | any           | yes              | yes                | yes                      |

Wizards stresses that a bracket is about intent, that one fast game does not
move a deck up, and that brackets guide a pregame conversation. So this module
only ever says "plays like at least bracket N, because ...", with the evidence,
and the player's own bracket still sets the on-track bar.

What is checked, and how:
- Game Changers: exactly, from Scryfall's game_changer flag (no list kept here).
- Mass land denial: card text patterns for Wizards' definition ("destroy,
  exile, and bounce other lands, keep lands tapped, or change what mana is
  produced by four or more lands per player"). Every flagged card is listed with
  the reason, because a pattern can be wrong. A two-card combo whose result is a
  land lock counts too, flagged as the tool's reading.
- Extra turns: card text. Whether they are chained is intent and is not judged.
- Two-card infinite combos: Commander Spellbook's bulk data, infinite by the
  combo's result names (goldfish.data.spellbook). Any in the list: bracket 3 at
  least. Ready by turn six in TOO_FAST_PCT% of games or more (early game):
  bracket 4 at least.
- Speed: from the simulation, the first turn the deck wins, by a milestone
  marked as its win (the player's, plus combos that win) or by the kill clock
  (every opponent dead). Too fast for a bracket when that happens within the
  bracket's turns in TOO_FAST_PCT% of games or more."""

from goldfish.brackets.card_text import extra_turns, mass_land_denial
from goldfish.brackets.content import content, make_reason
from goldfish.brackets.criteria import BRACKET_NAMES, MIN_TURNS
from goldfish.brackets.estimate import estimate
from goldfish.brackets.speed import NEVER, commander_alone_notes, early_combo_turns, early_infinite, first_win_turns, speed

__all__ = ["BRACKET_NAMES", "MIN_TURNS", "NEVER", "commander_alone_notes", "content", "early_combo_turns", "early_infinite",
           "estimate", "extra_turns", "first_win_turns", "make_reason", "mass_land_denial", "speed"]
