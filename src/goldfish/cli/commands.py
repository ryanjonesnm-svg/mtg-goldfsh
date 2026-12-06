"""One function per command. Each returns the process exit code."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from goldfish import engine
from goldfish.advice import check_and_advise, render_advice_text
from goldfish.check.text import render_check_text
from goldfish.cli.loading import (
    apply_bar_args,
    apply_goal_args,
    apply_land_range,
    apply_targets,
    card_index,
    combo_index,
    complete_settings,
    load_deck,
    load_deck_or_link,
    print_progress,
    refuse_if_strict,
    settings_from_args,
    write_output,
)
from goldfish.compare.paired import align, compare_results
from goldfish.compare.text import render_compare_text
from goldfish.data.scryfall import load_index
from goldfish.deck.importers.http import ImportFailed
from goldfish.report.build import build_report
from goldfish.report.html import render_html
from goldfish.report.text import render_text


def cmd_cards(args) -> int:
    """Download the card and combo data when the cache is a day old (or always
    with --force). A failed download keeps the older copy and says so."""
    cache = Path(args.cache_dir)
    idx = load_index(cache, refresh=True, force=args.force)
    print(f"{len(idx.by_name)} cards cached in {cache}")
    if idx.stale_reason:
        print(f"warning: {idx.stale_reason}", file=sys.stderr)
    combos, _ = combo_index(args.cache_dir, offline=False, force=args.force)
    if combos is not None:
        print(f"{len(combos)} two-card combos from Commander Spellbook cached in {cache}")
        if combos.stale_reason:
            print(f"warning: {combos.stale_reason}", file=sys.stderr)
    return 0


def cmd_static(args) -> int:
    settings = settings_from_args(args)
    deck = load_deck(args.deck, card_index(args), settings, args.commander)
    refuse_if_strict(deck, args.strict)
    report = build_report(deck, settings, None, None, None, 0)
    print(render_text(report))
    write_output(args.json, json.dumps(report, indent=2))
    if args.html:
        write_output(args.html, render_html(report))
    return 0


def cmd_sim(args) -> int:
    settings = settings_from_args(args)
    deck = load_deck(args.deck, card_index(args), settings, args.commander)
    refuse_if_strict(deck, args.strict)
    complete_settings(settings, [deck])
    prep = engine.prepare(deck, settings)
    policy = engine.MulliganPolicy(settings, engine.load_custom_keep(settings.mulligan_custom))
    started = time.time()
    res = engine.run([prep], settings, settings.seed, settings.iterations, args.workers)[0]
    elapsed = time.time() - started
    report = build_report(deck, settings, policy, res, settings.seed, settings.iterations)
    report["settings"]["elapsed_seconds"] = round(elapsed, 2)
    print(render_text(report, show_cards=not args.no_cards))
    print(f"\n({settings.iterations} games in {elapsed:.1f}s)", file=sys.stderr)
    write_output(args.json, json.dumps(report, indent=2))
    if args.html:
        write_output(args.html, render_html(report))
    return 0


def cmd_check(args) -> int:
    settings = settings_from_args(args)
    apply_bar_args(settings, args.bracket, args.on_track)
    apply_goal_args(settings, args.goal, args.aim_bracket)
    apply_land_range(settings, args.lands)
    index = card_index(args)
    try:
        deck = load_deck_or_link(args.deck, index, settings, args.commander)
    except ImportFailed as exc:
        raise ValueError(str(exc)) from exc
    refuse_if_strict(deck, args.strict)
    complete_settings(settings, [deck])
    apply_targets(settings, args.target or [])
    settings.validate()
    started = time.time()
    combos, combos_note = combo_index(args.cache_dir, args.offline)
    report = check_and_advise(deck, settings, index, args.workers, print_progress, experiments=not args.no_experiments,
                              combos=combos, combos_note=combos_note)
    if sys.stderr.isatty():
        print(file=sys.stderr)
    report["settings"]["elapsed_seconds"] = round(time.time() - started, 2)
    for w in report["warnings"]:
        print(f"[{w['kind']}] {w['message']}")
    print(render_advice_text(report["advice"]))
    print()
    print(render_check_text(report))
    print(f"\n(checked in {time.time() - started:.1f}s)", file=sys.stderr)
    write_output(args.json, json.dumps(report, indent=2))
    return 0


def cmd_serve(args) -> int:
    from goldfish.server.launch import serve  # FastAPI loads only for this command

    return serve(args.host, args.port, not args.no_browser, args.cache_dir, args.offline, args.scripts, args.workers)


def cmd_compare(args) -> int:
    settings = settings_from_args(args)
    index = card_index(args)
    a = load_deck(args.deck_a, index, settings, args.commander)
    b = load_deck(args.deck_b, index, settings, args.commander_b or args.commander)
    if a.name == b.name:
        a.name, b.name = f"A:{a.name}", f"B:{b.name}"
    refuse_if_strict(a, args.strict)
    refuse_if_strict(b, args.strict)
    complete_settings(settings, [a, b])
    slots_a, slots_b, paired, diff = align(a, b)
    prep_a = engine.prepare(a, settings, slots_a, missing_ok=True)
    prep_b = engine.prepare(b, settings, slots_b, missing_ok=True)
    policy = engine.MulliganPolicy(settings, engine.load_custom_keep(settings.mulligan_custom))
    started = time.time()
    res_a, res_b = engine.run([prep_a, prep_b], settings, settings.seed, settings.iterations, args.workers)
    elapsed = time.time() - started
    comparison = compare_results(res_a, res_b, settings, paired, policy)
    for label, deck in (("A", a), ("B", b)):
        for w in deck.warnings:
            print(f"[{label} {w.kind}] {w.message}")
    line = f"Seed {settings.seed} | {settings.iterations} games each | horizon {settings.horizon} | {settings.game}"
    print(render_compare_text(comparison, a.name, b.name, diff, line))
    print(f"\n({2 * settings.iterations} games in {elapsed:.1f}s)", file=sys.stderr)
    if args.json:
        out = {
            "comparison": comparison,
            "diff": diff,
            "a": build_report(a, settings, policy, res_a, settings.seed, settings.iterations),
            "b": build_report(b, settings, policy, res_b, settings.seed, settings.iterations),
        }
        write_output(args.json, json.dumps(out, indent=2))
    return 0
