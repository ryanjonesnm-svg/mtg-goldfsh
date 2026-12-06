"""The opponents a goldfish plays against: life, poison, commander damage
and a library.

They never block, cast anything or gain life. Each takes a turn after yours
in which they only draw, so milling them out works. The deck under test aims
at the opponent closest to losing, so damage is not wasted."""

from __future__ import annotations

from goldfish.engine.constants import (
    COMMANDER_DAMAGE_TO_LOSE,
    KILL_ALT_WIN,
    KILL_COMBAT,
    KILL_COMMANDER,
    KILL_DRAIN,
    KILL_MILL,
    KILL_NONE,
    KILL_POISON,
    OPPONENT_LIBRARY,
    POISON_TO_LOSE,
)


class Opponent:
    __slots__ = ("life", "start", "poison", "commander_damage", "out_by", "library")

    def __init__(self, life: int):
        self.life = life
        self.start = life
        self.poison = 0
        self.commander_damage: dict[int, int] = {}
        self.out_by = KILL_NONE  # how this opponent lost; KILL_NONE while still in
        self.library = OPPONENT_LIBRARY

    def copy(self) -> Opponent:
        o = Opponent(self.start)
        o.life, o.poison, o.out_by, o.library = self.life, self.poison, self.out_by, self.library
        o.commander_damage = dict(self.commander_damage)
        return o

    @property
    def alive(self) -> bool:
        return self.out_by == KILL_NONE

    def lose_life(self, n: int, how: int = KILL_DRAIN) -> int:
        """Life lost (0 when out already or n is not positive)."""
        if not self.alive or n <= 0:
            return 0
        self.life -= n
        if self.life <= 0:
            self.out_by = how
        return n

    def add_poison(self, n: int) -> None:
        if self.alive and n > 0:
            self.poison += n
            if self.poison >= POISON_TO_LOSE:
                self.out_by = KILL_POISON

    def mill(self, n: int) -> None:
        """Cards off the top into the graveyard. Losing comes at the next draw."""
        if self.alive and n > 0:
            self.library = max(0, self.library - n)

    def draw(self, n: int = 1) -> int:
        """Cards drawn. Drawing from an empty library loses the game."""
        drawn = 0
        for _ in range(n):
            if not self.alive:
                break
            if self.library == 0:
                self.out_by = KILL_MILL
                break
            self.library -= 1
            drawn += 1
        return drawn

    def combat_damage(self, n: int, commander: int | None, infect: bool, toxic: int) -> int:
        """Combat damage from one creature: poison instead of life loss with
        infect, plus toxic counters, plus commander damage from a commander.
        Returns the life lost."""
        if not self.alive or n <= 0:
            return 0
        lost = 0
        if infect:
            self.poison += n
        else:
            self.life -= n
            lost = n
        self.poison += toxic
        if commander is not None:
            self.commander_damage[commander] = self.commander_damage.get(commander, 0) + n
        if self.poison >= POISON_TO_LOSE:
            self.out_by = KILL_POISON
        elif commander is not None and self.commander_damage[commander] >= COMMANDER_DAMAGE_TO_LOSE:
            self.out_by = KILL_COMMANDER
        elif self.life <= 0:
            self.out_by = KILL_COMBAT
        return lost

    def lose_game(self, how: int = KILL_ALT_WIN) -> None:
        if self.alive:
            self.out_by = how

    def closeness(self, infect: bool, commander: int | None) -> int:
        """How much more of this kind of damage it takes to knock this opponent
        out: lower is closer. Used to aim at the opponent closest to losing."""
        if infect:
            return POISON_TO_LOSE - self.poison
        need = self.life
        if commander is not None:
            need = min(need, COMMANDER_DAMAGE_TO_LOSE - self.commander_damage.get(commander, 0))
        return need

    def life_lost(self) -> int:
        """Life lost, up to the starting total (the kill clock's damage measure)."""
        return min(self.start, self.start - self.life) if self.alive else self.start
