"""The command line arguments."""

from __future__ import annotations

import argparse

from goldfish.config.settings import BRACKET_ON_TRACK_PCT, GOALS
from goldfish.data.cache import default_cache_dir


def add_common_args(p: argparse.ArgumentParser, deck_args: int = 1) -> None:
    p.add_argument("--config", help="YAML config (milestones, horizon, thresholds, ...)")
    p.add_argument("--commander", action="append", help="commander name; repeat for partners. Overrides list hints")
    p.add_argument("--strict", action="store_true", help="refuse decks that break Commander deck rules (exit code 2)")
    p.add_argument("--scripts", help="directory of Tier 3 card scripts")
    p.add_argument("--json", help="write the full report as JSON to this path")
    p.add_argument("--cache-dir", help="cache directory for Scryfall and Commander Spellbook data (default: %(default)s)", default=str(default_cache_dir()))
    p.add_argument("--offline", action="store_true", help="never contact Scryfall or Commander Spellbook; use the cached data as is")


def add_simulation_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--iterations", "-n", type=int, help="games to simulate (default 10000)")
    p.add_argument("--seed", type=int, help="RNG seed (random if omitted; always recorded in the report)")
    p.add_argument("--horizon", type=int, help="turns per game (default 12)")
    p.add_argument("--game", choices=["multiplayer", "two_player"], help="turn structure (default multiplayer)")
    p.add_argument("--on-the-draw", action="store_true", help="two_player only: you are not the starting player")
    p.add_argument("--workers", type=int, help="processes (default: up to 8 for 2000+ games)")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="goldfish", description="Monte Carlo goldfish simulator for Commander decks.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("cards", help="download or refresh the Scryfall card data and the Commander Spellbook combo data")
    c.add_argument("--force", action="store_true", help="download even if the cache is fresh")
    c.add_argument("--cache-dir", default=str(default_cache_dir()))

    s = sub.add_parser("static", help="deck statistics with no simulation")
    s.add_argument("deck")
    add_common_args(s)
    s.add_argument("--html", help="write a self-contained HTML report to this path")

    m = sub.add_parser("sim", help="simulate games and report")
    m.add_argument("deck")
    add_common_args(m)
    add_simulation_args(m)
    m.add_argument("--html", help="write a self-contained HTML report to this path")
    m.add_argument("--no-cards", action="store_true", help="leave the per card fidelity table out of the text output")

    ck = sub.add_parser("check", help="is the deck on track for its target turns, and if not, why")
    ck.add_argument("deck", help="decklist file, or a deck link (Archidekt, TappedOut, Deckstats)")
    add_common_args(ck)
    add_simulation_args(ck)
    ck.add_argument("--target", action="append", metavar="MILESTONE=TURN",
                    help="set a milestone's target turn or range of turns, e.g. commander=4 or commander=4-6 (repeatable)")
    ck.add_argument("--bracket", type=int, choices=sorted(BRACKET_ON_TRACK_PCT), help="your Commander bracket; sets the on-track bar: "
                    + ", ".join(f"{b}: {p:g}%%" for b, p in BRACKET_ON_TRACK_PCT.items())
                    + ". Leave it out if you are not sure: the bar then comes from the bracket the check estimates")
    ck.add_argument("--on-track", type=float, metavar="PCT", help="share of games that must reach a milestone by its target turn; overrides the bracket")
    ck.add_argument("--lands", metavar="N or LOW-HIGH",
                    help="the land count you want to stay within, e.g. 37 or 36-38: the check suggests no land count outside it "
                         "unless a milestone is off track")
    ck.add_argument("--goal", choices=GOALS, help="what you want to find out: assess (where the deck is at; the default), lower (how "
                    "to lower its power level), consistency (how to hit your milestones more reliably) or power (how to win sooner)")
    ck.add_argument("--aim-bracket", type=int, choices=sorted(BRACKET_ON_TRACK_PCT), metavar="N",
                    help="with --goal lower, the bracket to bring the deck down to; with consistency, the bracket to stay within; "
                         "with power, the bracket to stay within or go up to (default: lower aims one below where the deck plays, "
                         "or at --bracket; consistency and power use --bracket, or the estimate)")
    ck.add_argument("--no-experiments", action="store_true",
                    help="skip the what-if experiments and the advice's measurements (faster, but no land or colour advice, and "
                         "the advice keeps to the bracket rules and lists)")

    sv = sub.add_parser("serve", help="start the app in your browser")
    sv.add_argument("--port", type=int, default=8765)
    sv.add_argument("--host", default="127.0.0.1", help="interface to listen on (default: this computer only)")
    sv.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    sv.add_argument("--cache-dir", default=str(default_cache_dir()))
    sv.add_argument("--offline", action="store_true", help="never contact Scryfall or Commander Spellbook; use the cached data as is")
    sv.add_argument("--scripts", help="directory of Tier 3 card scripts to apply to every deck")
    sv.add_argument("--workers", type=int, help="processes per simulation (default: up to 8)")

    cp = sub.add_parser("compare", help="compare two decklists with paired shuffles")
    cp.add_argument("deck_a")
    cp.add_argument("deck_b")
    add_common_args(cp)
    add_simulation_args(cp)
    cp.add_argument("--commander-b", action="append", help="commander for deck B if it differs from --commander")
    return ap
