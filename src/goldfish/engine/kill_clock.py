"""The kill clock: the opponents, your life, life loss aimed at opponents,
winning the game, and the turn every opponent is out."""

from __future__ import annotations

from goldfish.config.settings import STARTING_LIFE
from goldfish.engine.constants import KILL_ALT_WIN, KILL_DRAIN, KILL_NONE
from goldfish.engine.opponents import Opponent


class KillClock:
    """The kill clock: opponents, life and the kill turn."""

    def _seat_opponents(self) -> None:
        self.life = STARTING_LIFE
        self.opponents = [Opponent(STARTING_LIFE) for _ in range(self.settings.opponents)]
        self.kill_turn = 0
        self.kill_how = KILL_NONE

    def _target(self, infect: bool = False, commander: int | None = None) -> Opponent | None:
        """The opponent still in who is closest to losing to this kind of damage."""
        alive = [o for o in self.opponents if o.alive]
        if not alive:
            return None
        return min(alive, key=lambda o: o.closeness(infect, commander))

    def damage_each(self, n: int, self_too: bool = False, how: int = KILL_DRAIN) -> None:
        """Each opponent loses n life (and you too, for "each player")."""
        if self_too:
            self.life -= n
        for o in self.opponents:
            self._opponent_loses(o, n, how)
        self._check_kill(how)

    def damage_one(self, n: int, how: int = KILL_DRAIN) -> None:
        target = self._target()
        if target is not None:
            self._opponent_loses(target, n, how)
            self._check_kill(how)

    def gain_life(self, n: int) -> None:
        if n > 0:
            self.life += n
            self._fire("gain_life", amount=n)

    def win_game(self, how: int = KILL_ALT_WIN) -> None:
        for o in self.opponents:
            o.lose_game(how)
        self._check_kill(how)

    def _check_kill(self, how: int) -> None:
        if not self.kill_turn and not any(o.alive for o in self.opponents):
            self.kill_turn, self.kill_how = self.turn, how

    def _record_kill_clock(self, out: dict, g: int) -> None:
        col = self.turn - 1
        out["opp_out"][g, col] = sum(1 for o in self.opponents if not o.alive)
        out["opp_life_lost"][g, col] = sum(o.life_lost() for o in self.opponents)
