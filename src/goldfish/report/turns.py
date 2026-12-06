"""Turn statistics shared by the report's parts."""

from __future__ import annotations

import math

import numpy as np

NEVER = np.iinfo(np.int32).max  # later than any turn: a game that never got there


def percentile_turn(turns: np.ndarray, q: float) -> int | None:
    """Percentile over all games of the turn something happened (0 = never),
    counting never as later than any turn. None when the percentile falls among
    games that never got there."""
    vals = np.sort(np.where(turns > 0, np.asarray(turns, dtype=np.int32), NEVER))
    v = int(vals[max(0, math.ceil(q * len(vals)) - 1)])
    return None if v == NEVER else v
