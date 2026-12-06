"""Shared steps of the commands: settings, card data, decks and output files."""

from __future__ import annotations

import secrets
import sys
from pathlib import Path

from goldfish.config.milestones import default_milestones, parse_target
from goldfish.config.settings import Settings
from goldfish.config.whole_range import parse_whole_range
from goldfish.config.yaml_file import load_config
from goldfish.data.scryfall import CardIndex, load_index
from goldfish.data.spellbook import ComboIndex, load_combos
from goldfish.deck.build import apply_card_scripts, build_deck, load_deck_file
from goldfish.deck.importers.http import PasteNeeded
from goldfish.deck.importers.sites import import_url, looks_like_url
from goldfish.deck.model import Deck


def settings_from_args(args) -> Settings:
    s = load_config(args.config)
    if getattr(args, "iterations", None):
        s.iterations = args.iterations
    if getattr(args, "seed", None) is not None:
        s.seed = args.seed
    if getattr(args, "horizon", None):
        s.horizon = args.horizon
    if getattr(args, "game", None):
        s.game = args.game
    if getattr(args, "on_the_draw", False):
        s.on_the_play = False
    if args.scripts:
        s.scripts_dir = args.scripts
    return s


def apply_bar_args(settings: Settings, bracket: int | None, on_track: float | None) -> None:
    """Command line over config. A bracket given here replaces the config's bar,
    including one set by hand there; --on-track wins over any bracket."""
    if bracket is not None:
        settings.bracket = bracket
        settings.on_track_override = None
    if on_track is not None:
        settings.on_track_override = on_track


def apply_goal_args(settings: Settings, goal: str | None, aim: int | None) -> None:
    """--goal and --aim-bracket, over the config's goal and goal_bracket."""
    if goal is not None:
        settings.goal = goal
    if aim is not None:
        settings.goal_bracket = aim


def apply_land_range(settings: Settings, text: str | None) -> None:
    """--lands 37 or --lands 36-38, over the config's land_count."""
    if text is not None:
        settings.land_range = parse_whole_range(text, "--lands", "36-38")


def apply_targets(settings: Settings, specs: list[str]) -> None:
    """--target MILESTONE=TURN or MILESTONE=FROM-TO (a range such as 4-6), any number of times."""
    for spec in specs:
        mid, _, turn = spec.partition("=")
        ms = next((m for m in settings.milestones if m.id == mid.strip()), None)
        try:
            start, by = parse_target(turn) if ms is not None and turn.strip() else (None, None)
        except ValueError:
            by = None
        if ms is None or by is None:
            known = ", ".join(m.id for m in settings.milestones)
            raise ValueError(f"--target expects MILESTONE=TURN or MILESTONE=FROM-TO (such as commander=4-6) with a known "
                             f"milestone id ({known}), got {spec!r}")
        ms.target_from, ms.target_turn = start, by


def complete_settings(settings: Settings, decks: list[Deck]) -> None:
    """Default milestones from the first deck's commanders when none are set, and a seed."""
    if not settings.milestones:
        cmds = [decks[0].cards[c] for c in decks[0].commanders]
        mv = min((c.mana_value for c in cmds), default=None)
        settings.milestones = default_milestones([c.name for c in cmds], mv)
        settings.milestones_are_default = True
    if settings.seed is None:
        settings.seed = secrets.randbelow(2**31)
    settings.validate()


def card_index(args) -> CardIndex:
    return load_index(Path(args.cache_dir), refresh=not args.offline)


def combo_index(cache_dir: str, offline: bool, force: bool = False) -> tuple[ComboIndex | None, str | None]:
    """Commander Spellbook's two-card combos, or (None, why not). Combos are
    optional: without them the bracket check says they were not checked."""
    try:
        return load_combos(Path(cache_dir), refresh=not offline, force=force), None
    except (OSError, ValueError, KeyError) as exc:  # network, file and format problems
        print(f"warning: two-card combos not checked: {exc}", file=sys.stderr)
        return None, f"Two-card combos were not checked: {exc}."


def load_deck(path, index: CardIndex, settings: Settings, commanders) -> Deck:
    deck = load_deck_file(path, index, commander_names=commanders, role_overrides=settings.role_overrides or None)
    apply_card_scripts(deck, settings.scripts_dir)
    return deck


def load_deck_or_link(source: str, index: CardIndex, settings: Settings, commanders) -> Deck:
    """A decklist file, or a link to a deck on a supported site."""
    if Path(source).exists() or not looks_like_url(source):
        return load_deck(source, index, settings, commanders)
    res = import_url(source)
    if isinstance(res, PasteNeeded):
        steps = "\n".join(f"  {i}. {s}" for i, s in enumerate(res.steps, start=1))
        raise ValueError(f"{res.site}: {res.reason}\nSave the deck as a text file instead:\n{steps}")
    print(f"imported '{res.name}' from {res.site}", file=sys.stderr)
    for note in res.notes:
        print(f"  note: {note}", file=sys.stderr)
    deck = build_deck(res.text, index, name=res.name, commander_names=commanders, role_overrides=settings.role_overrides or None)
    apply_card_scripts(deck, settings.scripts_dir)
    return deck


def refuse_if_strict(deck: Deck, strict: bool) -> None:
    if strict and deck.legality_problems:
        print(f"Refusing '{deck.name}' (--strict): it breaks Commander deck rules.", file=sys.stderr)
        for w in deck.legality_problems:
            print(f"  {w.message}", file=sys.stderr)
        raise SystemExit(2)


def write_output(path: str | None, text: str) -> None:
    if path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text, encoding="utf-8")
        print(f"wrote {path}", file=sys.stderr)


def print_progress(phase: str, done: int, total: int) -> None:
    """Progress on one terminal line, only when a person is watching."""
    if sys.stderr.isatty():
        print(f"\r{phase}: {done}/{total}   ", end="", file=sys.stderr, flush=True)
