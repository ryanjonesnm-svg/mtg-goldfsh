"""The opening hand must match the hypergeometric closed form: if it does not,
nothing built on top of it can be trusted.

This drives the engine's own opening hand code (Game.opening_hand: seeded
permutation, top seven), with a keep-everything policy so no mulligan
intervenes. Library sizes are 99 (one commander) and 98 (partners), because the
commander starts in the command zone, not the library.
"""

from __future__ import annotations

from math import comb, sqrt

import numpy as np
import pytest

from conftest import settings
from goldfish.engine import Game, MulliganPolicy, prepare

N_GAMES = 60_000
Z = 4.5  # per bucket tolerance in standard errors; false alarm odds are tiny


def hypergeom(k: int, lands: int, size: int, draws: int = 7) -> float:
    return comb(lands, k) * comb(size - lands, draws - k) / comb(size, draws)


@pytest.mark.parametrize(
    "commanders,lands",
    [(["Blue Commander"], 37), (["Blue Commander"], 30), (["Blue Commander", "Azorius Boss"], 36)],
)
def test_opening_hand_matches_hypergeometric(make_deck, commanders, lands):
    size = 100 - len(commanders)
    spells = size - lands
    lines = [f"{lands} Island", f"{spells} Bear"] + [f"1 {c}" for c in commanders]
    deck = make_deck(lines, commander=commanders)
    assert len(deck.library) == size

    s = settings(keep_lands=[(0, 7)])
    prep = prepare(deck, s)
    policy = MulliganPolicy(s)
    island = deck.cid("Island")

    counts = np.zeros(8, dtype=np.int64)
    for g in range(N_GAMES):
        game = Game(prep, s, policy, np.random.default_rng([12345, g]))
        hand = game.opening_hand()
        assert len(hand) == 7 and game.mulligans == 0
        assert len(game.library) == size - 7
        counts[sum(1 for c in hand if c == island)] += 1

    empirical = counts / N_GAMES
    for k in range(8):
        p = hypergeom(k, lands, size)
        tol = Z * sqrt(p * (1 - p) / N_GAMES) + 1e-4
        assert abs(empirical[k] - p) <= tol, f"k={k}: empirical {empirical[k]:.5f} vs closed form {p:.5f} (tol {tol:.5f})"

    # The cheaper second assertion: expected lands in an opening seven is 7L/N.
    mean = float((np.arange(8) * counts).sum() / N_GAMES)
    expected = 7 * lands / size
    var = 7 * (lands / size) * (1 - lands / size) * (size - 7) / (size - 1)
    assert abs(mean - expected) <= Z * sqrt(var / N_GAMES)


def test_distribution_sums_to_one():
    assert abs(sum(hypergeom(k, 37, 99) for k in range(8)) - 1) < 1e-12
