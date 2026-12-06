"""Spells that sit in hand and do nothing measurable for the plan, for the
consistency and power goals.

The spells most often stuck in hand by the focus turn, whose text the
simulator reads in full, are each cut alone for a blank card of the same mana
value, over the base run's shuffles. A card whose cut changes nothing on any
measure is dead weight. Up to MAX_PACKAGE of those are then swapped together
for each replacement the goal asks for and played again: plain 2 mana rocks
for power, rocks and plain draw twos for consistency.

A card is never judged by a straight swap for a rock: in a goldfish, more ramp
nearly always helps, so that would flag almost any card. A card whose text is
partly read is left out, as cutting it would only show the simulator's blind
spot."""

from __future__ import annotations

from goldfish.advice.measures import all_metrics, change_text, measure
from goldfish.advice.recommendation import recommendation
from goldfish.advice.swaps import Replacements, Swap, play
from goldfish.advice.thresholds import MAX_IDLE_SWAPS, MAX_PACKAGE, MIN_DRAWN_PCT, PLAN_GAMES, SWAP_GAMES
from goldfish.brackets.criteria import TOO_FAST_PCT
from goldfish.cards.fidelity import FULL, text_read
from goldfish.check.run import CheckRun
from goldfish.config.settings import Settings
from goldfish.data.scryfall import CardIndex
from goldfish.deck.model import Deck

STYLE_WORDS = {"rock": "plain 2 mana rocks", "draw": "plain draw twos"}


def protected_names(settings: Settings) -> set[str]:
    """The player's milestone cards: never measured as cuts."""
    return {nm for m in settings.milestones if not m.auto for nm in m.cards}


def candidates(run: CheckRun, deck: Deck, protected: set[str]) -> tuple[list[tuple[int, dict]], list[str]]:
    """The spells to measure, most often stuck in hand first, and those left
    out because the simulator does not read all their text."""
    out, partly_read = [], []
    for r in run.report["check"]["stuck_cards"]:
        if r["held"] or r["name"] in protected or r["drawn_pct"] < MIN_DRAWN_PCT:
            continue
        cid = deck.cid(r["name"])
        if cid is None or cid not in deck.library:
            continue
        if text_read(deck.cards[cid]) != FULL:
            partly_read.append(r["name"])
            continue
        if len(out) < MAX_IDLE_SWAPS:
            out.append((cid, r))
    return out, partly_read


def measure_idle(run: CheckRun, deck: Deck, index: CardIndex, limit_turn: int | None, styles: tuple[str, ...], workers, say) -> dict:
    """Each candidate cut alone for a blank card of the same cost, then the
    dead weight swapped together for each replacement style. Returns the
    rows, the packages (one per style, or none) and the cards left unread."""
    settings = run.settings
    cands, partly_read = candidates(run, deck, protected_names(settings))
    out = {"rows": [], "packages": [], "partly_read": partly_read, "games": 0}
    if not cands:
        return out
    blank = Replacements(deck, index, "blank")
    n = min(settings.iterations, SWAP_GAMES)
    swaps = [Swap(f"cut {deck.cards[cid].name}", [cid], [blank.for_card(cid)]) for cid, _ in cands]
    results = play(deck, settings, swaps, n, workers, say, "Measuring what the cards that sit in hand do")
    for (cid, r), swap, (_, res) in zip(cands, swaps, results):
        m = measure(run.base, res, settings, n, limit_turn)
        out["rows"].append({"card": r["name"], "stuck_pct": r["stuck_pct"], "mana_value": r["mana_value"], "role": r["role"],
                            "replaced_by": swap.add[0].name, "measures": m,
                            "dead_weight": not any(x["effect"] < 0 for x in all_metrics(m))})
    out["games"] = n
    idle = [x for x in out["rows"] if x["dead_weight"]][:MAX_PACKAGE]
    if idle:
        n_pkg = min(settings.iterations, PLAN_GAMES)
        pkg_cids = [deck.cid(x["card"]) for x in idle]
        made = [(style, Replacements(deck, index, style).for_card(pkg_cids[0])) for style in styles]
        played = play(deck, settings, [Swap(f"package {style}", pkg_cids, [card] * len(pkg_cids)) for style, card in made],
                      n_pkg, workers, say, "Measuring the swaps together")
        for (style, card), (_, res) in zip(made, played):
            out["packages"].append({"style": style, "cards": [x["card"] for x in idle], "replaced_by": card.name,
                                    "replaced_by_words": STYLE_WORDS[style], "games": n_pkg,
                                    "measures": measure(run.base, res, settings, n_pkg, limit_turn)})
    return out


def package_changes(pkg: dict, which=None) -> tuple[list[str], list[str]]:
    """What got better and worse with a package, as text; `which` picks the measures to list (all of them by default)."""
    ms = which(pkg["measures"]) if which else all_metrics(pkg["measures"])
    return ([change_text(x) for x in ms if x["effect"] > 0], [change_text(x) for x in ms if x["effect"] < 0])


def too_fast_note(pkg: dict, target: int, limit_turn: int | None) -> str:
    wb = pkg["measures"].get("win_by")
    if limit_turn and wb and wb["b"] >= TOO_FAST_PCT:
        return (f" Careful: the deck would then win by T{limit_turn} in {wb['b']:.1f}% of games, too fast for bracket {target} "
                f"({TOO_FAST_PCT:g}% or more).")
    return ""


IDLE_INTRO = ("Cutting each of these alone for a blank card of the same cost changed nothing the tool measures, and the simulator "
              "reads all their text.")
IDLE_KEEP_NOTE = (" If they are there for what a goldfish cannot see (protection, answers, the table), keep them; if not, a card "
                  "that ramps, draws or wins would do more.")


def unread_rec(partly_read: list[str]) -> dict | None:
    if not partly_read:
        return None
    return recommendation("info", "Not measured: text the simulator does not fully read",
                          "These sit in hand often, but part of their text is not modelled, so cutting them would only show the "
                          "simulator's blind spot: " + ", ".join(partly_read[:10]) + ".", basis="check")


def pulling_weight_rec(rows: list[dict]) -> dict:
    return recommendation("keep", "The spells that sit in hand still pull their weight",
                          f"Cutting any of the {len(rows)} spells that sit in hand most for a blank card of the same cost made the "
                          "deck measurably slower or less reliable.", basis="measured")
