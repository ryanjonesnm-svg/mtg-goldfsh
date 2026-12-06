"""The London mulligan policy, and loading a custom keep function."""

from __future__ import annotations

import math
import os

from goldfish.cards.scripts import load_module
from goldfish.config.settings import Settings


class MulliganPolicy:
    def __init__(self, settings: Settings, custom=None):
        self.free = settings.free_mulligan
        self.ranges = settings.keep_ranges
        self.custom = custom

    def describe(self) -> str:
        parts = []
        for stage, (lo, hi) in enumerate(self.ranges):
            parts.append(f"{self.stage_label(stage)}: keep {lo} to {hi} lands")
        parts.append(f"{self.stage_label(len(self.ranges))} or smaller: always keep")
        text = "; ".join(parts)
        if self.custom is not None:
            text = "custom keep function; bottoming as default"
        free = "first mulligan free (rule 103.5c)" if self.free else "no free mulligan"
        return f"London mulligan, {free}. {text}. Bottom: move land count toward the middle of the keep range, then highest mana value first."

    def hand_size(self, stage: int) -> int:
        bottom = max(0, stage - 1) if self.free else stage
        return 7 - bottom

    def stage_label(self, stage: int) -> str:
        size = self.hand_size(stage)
        if self.free and stage == 1:
            return "free 7"
        if stage == 0:
            return "first 7"
        return f"{size} cards"

    def keep(self, lands: int, stage: int, hand, cards) -> bool:
        if self.hand_size(stage) <= 0:
            return True
        if self.custom is not None:
            return bool(self.custom(lands=lands, stage=stage, hand_size=self.hand_size(stage), hand=[cards[c].name for c in hand]))
        if stage >= len(self.ranges):
            return True
        lo, hi = self.ranges[stage]
        return lo <= lands <= hi

    def target_lands(self, stage: int) -> int:
        size = self.hand_size(stage)
        rng = self.ranges[min(stage, len(self.ranges) - 1)] if self.ranges else (2, 4)
        mid = round((rng[0] + rng[1]) / 2)
        return min(mid, math.ceil(size / 2))


def load_custom_keep(spec: str | None):
    """A custom keep function from "path/to/file.py:function", or None."""
    if not spec:
        return None
    path, _, fn = spec.rpartition(":")
    if not path or not fn:
        raise ValueError(f"mulligan custom must be 'path/to/file.py:function', got {spec!r}")
    return getattr(load_module(os.path.abspath(path)), fn)
