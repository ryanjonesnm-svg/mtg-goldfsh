"""Simulation settings and the deck check's on-track bar."""

from __future__ import annotations

from dataclasses import dataclass, field

from goldfish.config.milestones import CARD_TYPES_NEEDED, MILESTONE_TYPES, Milestone
from goldfish.config.whole_range import format_whole_range

MULTIPLAYER_KEEP = [(3, 5), (2, 5), (2, 4)]
TWO_PLAYER_KEEP = [(2, 5), (2, 4)]
MULTIPLAYER_OPPONENTS = 3  # a four player pod
STARTING_LIFE = 40  # every player's, in Commander

# The deck check's on-track bar: the share of games that must reach a milestone
# by its target turn. It rises with the Commander bracket, because a higher
# bracket expects a deck to do its thing more reliably.
BRACKET_ON_TRACK_PCT = {1: 50.0, 2: 65.0, 3: 75.0, 4: 85.0, 5: 95.0}
DEFAULT_ON_TRACK_PCT = 75.0  # with no bracket and no estimate (the deck check always makes one)

# What the player wants from the deck check (goldfish.advice): to know where the
# deck stands, to lower its power level, to make it more consistent, or to raise
# its power level.
GOALS = ("assess", "lower", "consistency", "power")
GOAL_WORDS = {"assess": "assess", "where": "assess", "lower": "lower", "consistency": "consistency", "consistent": "consistency",
              "power": "power"}
SPLIT_GOAL_WORDS = ("raise", "higher")  # one goal once, now consistency or power


def parse_goal(value) -> str:
    """A goal from a config or request value: assess (the default), lower,
    consistency or power."""
    if value is None or value == "":
        return "assess"
    word = str(value).strip().lower()
    if word in SPLIT_GOAL_WORDS:
        raise ValueError(f"goal {value!r} is now two goals: consistency (hit your milestones more reliably) or power "
                         "(win sooner, within or up to a bracket)")
    goal = GOAL_WORDS.get(word)
    if goal is None:
        raise ValueError(f"goal must be one of {', '.join(GOALS)}, not {value!r}")
    return goal


def parse_bracket(value) -> int | None:
    """A Commander bracket from a config or request value: 1 to 5, or None for
    not given or "unsure" (the check then judges against its own estimate)."""
    if value is None or value == "" or (isinstance(value, str) and value.strip().lower() in ("unsure", "not sure")):
        return None
    try:
        b = int(value)
    except (TypeError, ValueError):
        b = None
    if b not in BRACKET_ON_TRACK_PCT or str(value).strip() != str(b):
        raise ValueError(f"bracket must be a whole number from 1 to 5, not {value!r}")
    return b


@dataclass
class Settings:
    horizon: int = 12
    iterations: int = 10_000
    seed: int | None = None
    game: str = "multiplayer"  # or two_player
    on_the_play: bool = True  # two_player only
    keep_lands: list[tuple[int, int]] | None = None  # per mulligan stage; None means default for the game
    mulligan_custom: str | None = None  # "path/to/file.py:function"
    screw_turn: int = 4
    screw_max_lands: int = 2
    flood_turn: int = 8
    flood_fraction: float = 0.6
    bracket: int | None = None  # the player's Commander bracket 1 to 5; None means not sure
    on_track_override: float | None = None  # a bar set by hand; wins over the bracket
    bracket_estimate: int | None = None  # set by the deck check; used for the bar when the player was not sure
    # The land count the player wants to stay within, (low, high) with low equal to high for one count. The deck
    # check then never suggests a land count outside it unless a milestone is off track; None means no preference.
    land_range: tuple[int, int] | None = None
    goal: str = "assess"  # GOALS: what the player wants the check to tell them
    # The bracket the advice aims for: lower to it, or improve the deck within it. None
    # lets the advice pick (goldfish.advice.goals.target_bracket).
    goal_bracket: int | None = None
    milestones: list[Milestone] = field(default_factory=list)
    milestones_are_default: bool = False
    role_overrides: dict[str, str] = field(default_factory=dict)
    scripts_dir: str | None = None

    @property
    def free_mulligan(self) -> bool:
        return self.game == "multiplayer"

    @property
    def opponents(self) -> int:
        """Opponents at the table: three in a multiplayer pod, one in a duel."""
        return MULTIPLAYER_OPPONENTS if self.game == "multiplayer" else 1

    @property
    def skip_first_draw(self) -> bool:
        return self.game == "two_player" and self.on_the_play

    @property
    def keep_ranges(self) -> list[tuple[int, int]]:
        if self.keep_lands is not None:
            return [tuple(r) for r in self.keep_lands]
        return MULTIPLAYER_KEEP if self.free_mulligan else TWO_PLAYER_KEEP

    @property
    def on_track_pct(self) -> float:
        """A milestone is on track when at least this share of games reach it by
        its target turn: the bar set by hand, else the player's bracket's, else
        the estimated bracket's (player not sure), else 75%."""
        if self.on_track_override is not None:
            return float(self.on_track_override)
        if self.bracket is not None:
            return BRACKET_ON_TRACK_PCT[self.bracket]
        if self.bracket_estimate is not None:
            return BRACKET_ON_TRACK_PCT[self.bracket_estimate]
        return DEFAULT_ON_TRACK_PCT

    @property
    def on_track_basis(self) -> str:
        """Where the bar came from, in words, for the report."""
        if self.on_track_override is not None:
            if self.bracket is not None:
                return f"set by hand; bracket {self.bracket} would use {BRACKET_ON_TRACK_PCT[self.bracket]:g}%"
            return "set by hand"
        if self.bracket is not None:
            return f"bracket {self.bracket}"
        if self.bracket_estimate is not None:
            return f"estimated bracket {self.bracket_estimate}, as you were not sure"
        return f"no bracket given, so the default {DEFAULT_ON_TRACK_PCT:g}%"

    @property
    def land_range_text(self) -> str:
        """The land range as the player typed it, "36-38" or "37"; "" with none."""
        return format_whole_range(*self.land_range) if self.land_range else ""

    def validate(self) -> None:
        if self.game not in ("multiplayer", "two_player"):
            raise ValueError(f"game must be multiplayer or two_player, not {self.game!r}")
        if self.horizon < 1 or self.horizon > 40:
            raise ValueError("horizon_turns must be between 1 and 40")
        if self.iterations < 1:
            raise ValueError("iterations must be at least 1")
        if not 1 <= self.screw_turn <= self.horizon or not 1 <= self.flood_turn <= self.horizon:
            raise ValueError("screw and flood turns must be inside the horizon")
        if self.bracket is not None and self.bracket not in BRACKET_ON_TRACK_PCT:
            raise ValueError(f"bracket must be a whole number from 1 to 5, not {self.bracket!r}")
        if not 1 <= self.on_track_pct <= 100:
            raise ValueError("the on-track bar must be between 1 and 100 percent of games")
        if self.goal not in GOALS:
            raise ValueError(f"goal must be one of {', '.join(GOALS)}, not {self.goal!r}")
        if self.goal_bracket is not None and self.goal_bracket not in BRACKET_ON_TRACK_PCT:
            raise ValueError(f"the bracket to aim for must be a whole number from 1 to 5, not {self.goal_bracket!r}")
        if self.land_range is not None and not 1 <= self.land_range[0] <= self.land_range[1] <= 99:
            raise ValueError(f"the land count you want must be from 1 to 99 lands, not {self.land_range_text}")
        ids = [m.id for m in self.milestones]
        if len(ids) != len(set(ids)):
            raise ValueError(f"duplicate milestone ids: {ids}")
        for m in self.milestones:
            if m.target_turn is not None and not 1 <= m.target_turn <= self.horizon:
                raise ValueError(f"milestone {m.id}: target turn {m.target_turn} is outside the {self.horizon} turn horizon")
            if m.target_from is not None and (m.target_turn is None or not 1 <= m.target_from < m.target_turn):
                raise ValueError(f"milestone {m.id}: a target range must start at turn 1 or later and before its last turn")
            if m.type not in MILESTONE_TYPES:
                raise ValueError(f"milestone {m.id}: unknown type {m.type!r}; expected one of {MILESTONE_TYPES}")
            if m.type in CARD_TYPES_NEEDED and not m.cards:
                raise ValueError(f"milestone {m.id}: type {m.type} needs a 'cards' list")
            if m.type == "some_on_battlefield" and not 1 <= m.count <= len(m.cards):
                raise ValueError(f"milestone {m.id}: some_on_battlefield needs a 'count' from 1 to the number of cards listed")
            if m.type == "mana_available" and m.amount < 1:
                raise ValueError(f"milestone {m.id}: mana_available needs 'amount' of at least 1")
            if m.type == "count_type" and (not m.card_type or m.count < 1):
                raise ValueError(f"milestone {m.id}: count_type needs 'card_type' and 'count'")
            if m.type == "combo" and len(m.cards) < 2:
                raise ValueError(f"milestone {m.id}: a combo needs at least two cards")
