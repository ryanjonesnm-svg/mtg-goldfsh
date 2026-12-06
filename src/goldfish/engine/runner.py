"""The Monte Carlo runner: seeded games, split across processes.

Each worker process watches the process that started it and ends as soon as
that one does, so a run that is stopped (or killed for taking too long)
leaves nothing running behind it."""

from __future__ import annotations

import math
import multiprocessing
import os
import threading
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from goldfish.cards.scripts import load_module
from goldfish.config.settings import Settings
from goldfish.deck.model import Deck
from goldfish.engine.game import Game
from goldfish.engine.mulligan import MulliganPolicy, load_custom_keep
from goldfish.engine.prepared import Prepared
from goldfish.engine.results import allocate_results


def load_card_scripts(deck: Deck) -> dict:
    """The Tier 3 script module of each scripted card, by card id."""
    return {cid: load_module(c.script) for cid, c in enumerate(deck.cards) if c.script}


def _end_with_parent() -> None:
    """Worker initializer: a thread that waits for the parent process to
    end, then ends this one at once, even in the middle of a game."""
    parent = multiprocessing.parent_process()
    if parent is None:
        return

    def watch() -> None:
        parent.join()
        os._exit(1)

    threading.Thread(target=watch, daemon=True, name="end-with-parent").start()


def _run_chunk(args):
    preps, settings, seed, start, stop = args
    policy = MulliganPolicy(settings, load_custom_keep(settings.mulligan_custom))
    outs = []
    script_maps = [load_card_scripts(p.deck) for p in preps]
    H, M = settings.horizon, len(settings.milestones)
    for p in preps:
        outs.append(allocate_results(stop - start, H, M, len(p.deck.cards)))
    for g in range(start, stop):
        for prep, out, scripts in zip(preps, outs, script_maps):
            rng = np.random.default_rng([seed, g])
            Game(prep, settings, policy, rng, scripts).play(out, g - start)
    return start, outs


def run(
    preps: list[Prepared],
    settings: Settings,
    seed: int,
    iterations: int,
    workers: int | None = None,
    progress=None,
):
    """Run every prepared deck over the same per game seeds. Returns one result dict per deck.

    progress, if given, is called as progress(games_done, iterations) as chunks finish.
    """
    if workers is None:
        workers = min(os.cpu_count() or 1, 8) if iterations * len(preps) >= 2000 else 1
    H, M = settings.horizon, len(settings.milestones)
    results = [allocate_results(iterations, H, M, len(p.deck.cards)) for p in preps]

    def merge(start, outs):
        for res, out in zip(results, outs):
            n = len(out["mulligans"])
            for k, arr in out.items():
                res[k][start : start + n] = arr

    done = 0
    if workers <= 1:
        size = max(1, math.ceil(iterations / 10)) if progress else iterations
        for s in range(0, iterations, size):
            start, outs = _run_chunk((preps, settings, seed, s, min(iterations, s + size)))
            merge(start, outs)
            done += len(outs[0]["mulligans"]) if outs else 0
            if progress:
                progress(done, iterations)
    else:
        size = math.ceil(iterations / (workers * 4))
        jobs = [(preps, settings, seed, s, min(iterations, s + size)) for s in range(0, iterations, size)]
        with ProcessPoolExecutor(max_workers=workers, initializer=_end_with_parent) as ex:
            for start, outs in ex.map(_run_chunk, jobs):
                merge(start, outs)
                done += len(outs[0]["mulligans"]) if outs else 0
                if progress:
                    progress(done, iterations)
    return results
