"""Deck check: does the deck reach its milestones by the turns the player set, and if not, why.

Four layers:

0. Bracket estimate (goldfish.brackets): which bracket the deck plays like,
   from its list (Game Changers, mass land denial, extra turns, two-card
   infinite combos) and from how early the simulation reaches its win.
1. On track. For each milestone with a target turn, the share of games that
   reach it by that turn, against the on-track bar. The bar follows the
   player's Commander bracket (50, 65, 75, 85 or 95% of games for brackets 1 to
   5), or the estimated bracket when the player is not sure, unless the player
   sets it by hand.
2. Diagnosis from the base run: land drops, screw and flood, colour screw by
   the colour that was missing, turns where nothing was cast and why, and the
   cards that sit in hand.
3. What-if experiments. Small changes to the deck (more or fewer lands, a
   colour swap, some interaction or tutors swapped for mana rocks) are played
   over exactly the same shuffles as the base run: the changed cards take the
   library slots of the cards they replace, and every game uses the same seed.
   Differences are measured game by game with 95% intervals, so a finding like
   "two more lands raise this from 61% to 68%" is measured, not guessed.

Land and colour advice comes only from these experiments on the player's own
deck, never from published formulas. A goldfish has no
opponent, so interaction is only ever measured as a cost, never as a benefit.

    run.py          run_check(): the whole check; run_check_parts() also keeps the base run for the advice
    on_track.py     on track per milestone, the focus turn and the verdict
    diagnostics.py  stalls, stuck cards and the hand by role
    experiments.py  designing and measuring the what-if experiments
    variants.py     plain test cards and deck variants
    findings.py     graded conclusions with their evidence
    text.py         the check as plain text
    thresholds.py   the check's judgement calls
    wording.py      labels and caveats"""

from goldfish.check.on_track import milestone_status, verdict
from goldfish.check.run import CheckRun, Progress, run_check, run_check_parts
from goldfish.check.text import render_check_text
from goldfish.check.variants import TEST_ROCK, experiment_card_model, make_variant

__all__ = ["CheckRun", "Progress", "TEST_ROCK", "experiment_card_model", "make_variant", "milestone_status", "render_check_text",
           "run_check", "run_check_parts", "verdict"]
