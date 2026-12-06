"""The opponents' turns, after yours: each still in has an upkeep, draws a
card (losing if their library is empty) and has an end step. They do nothing
else, but your "each upkeep", "each opponent's upkeep", "each end step" and
"whenever an opponent draws" triggers fire on their turns."""

from __future__ import annotations


class OpponentTurns:
    """The opponents' turns."""

    def _opponent_turns(self) -> None:
        for o in self.opponents:
            if self.kill_turn:
                return
            if not o.alive:
                continue
            self._fire("upkeep", player=o)
            if o.alive:
                self._opponent_draws(o, 1)
            if o.alive:
                self._fire("end", player=o)
