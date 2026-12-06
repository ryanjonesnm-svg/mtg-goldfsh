"""Advice for the player's goal: what the deck check's numbers mean for what
they want to do with the deck. The app asks before the check runs, and
`goldfish check --goal` sets it:

- assess: where the deck is at. Its bracket, its speed against each bracket's
  turns and its consistency, with the check's main findings.
- lower: lower its power level, to a bracket below where it plays. The cuts
  Wizards' bracket rules require (Game Changers, mass land denial, extra
  turns, two-card infinite combos), then the cards measured to speed it up
  most, until the cut list, played over the same shuffles, wins no faster than
  the target bracket allows.
- consistency: make it more consistent within a bracket, judged by the
  milestones. The check's land, colour and card draw findings, and the cards
  that do nothing measurable, swapped for rocks and for card draw.
- power: raise its power level within, or up to, a bracket, judged by how
  soon it wins. The check's experiments that bring the win sooner, the cards
  that do nothing measurable swapped for rocks, and what the bracket still
  allows (Game Changers, two-card combos one card away), which is listed but
  not played.

Every recommendation says what it rests on: a bracket rule, a measurement
(paired games, 95% intervals), the check's findings, or a suggestion the tool
did not play.

    run.py             check_and_advise(): the deck check, then the advice
    goals.py           the goals and the bracket each aims for
    scorecard.py       where the deck stands (every goal starts from it)
    assess.py          the "where is it at" advice
    lower.py           lowering the power level: rule cuts, speed cuts, the cut list
    consistency.py     making it more consistent
    power.py           raising its power level
    idle_cards.py      the spells that sit in hand and do nothing measurable (both of the above)
    room.py            what a bracket allows: rule cuts first, speed headroom, Game Changers, combos
    swaps.py           cutting cards for test cards over the base run's shuffles
    measures.py        what a swap changed: win speed, early combos, milestones
    recommendation.py  the shape of one recommendation and what it rests on
    method.py          how each goal's advice was worked out, in words
    text.py            the advice as plain text
    thresholds.py      the advice's judgement calls"""

from goldfish.advice.goals import LABELS, QUESTION, target_bracket
from goldfish.advice.run import advise, check_and_advise
from goldfish.advice.text import render_advice_text

__all__ = ["LABELS", "QUESTION", "advise", "check_and_advise", "render_advice_text", "target_bracket"]
