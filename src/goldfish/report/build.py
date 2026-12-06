"""The simulation report as a dict (also the JSON output)."""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from goldfish import __version__
from goldfish.config.settings import Settings
from goldfish.deck.model import Deck
from goldfish.engine.constants import BOARD_CAP
from goldfish.engine.mulligan import MulliganPolicy
from goldfish.mana.colours import letters_of
from goldfish.report.kill_clock import COMBAT_POLICY, kill_clock_summary
from goldfish.report.static import static_stats
from goldfish.report.turns import percentile_turn

LAND_POLICY = (
    "Play an untapped land if it lets you cast something you otherwise could not this turn; "
    "otherwise play a tapped land; among equals, the land making the colour you have fewest sources of. "
    "Fetches crack immediately. Modal double faced lands only when no other land is in hand."
)
CAST_POLICY = (
    "Greedy each main phase: rocks that pay for themselves (Sol Ring), then commander, milestone cards and payoffs, "
    "then other ramp (cheapest first), then draw and tutors, then everything else (biggest first). "
    "A rock is cast before a plan card when the plan card stays castable afterwards. "
    "Rituals only when they enable another spell. Removal and interaction are held; damage aimed only at players "
    "is cast like any other spell. An Aura waits for a creature to go on. "
    "\"Choose one\" takes the mode most useful in a goldfish: toward a win, then cards, then mana and the board. "
    "Altars sacrifice tokens only, and they and Spirit Guides pay only when a spell needs their mana."
)
SCRYFALL_CREDIT = "Card data from Scryfall (scryfall.com). Not produced by or endorsed by Scryfall or Wizards of the Coast."


def summarise(res: dict, settings: Settings, policy: MulliganPolicy) -> dict:
    n = len(res["mulligans"])
    H = settings.horizon
    milestones = []
    for k, ms in enumerate(settings.milestones):
        turns = res["milestones"][:, k]
        hist = [int((turns == t).sum()) for t in range(1, H + 1)]
        never = int((turns == 0).sum())
        cum = np.cumsum(hist) / n
        milestones.append(
            {
                "id": ms.id,
                "label": ms.label,
                "description": ms.describe(),
                "histogram": hist,
                "never": never,
                "never_pct": round(100 * never / n, 2),
                "p25": percentile_turn(turns, 0.25),
                "median": percentile_turn(turns, 0.50),
                "p75": percentile_turn(turns, 0.75),
                "by_turn_pct": [round(100 * float(c), 2) for c in cum],
            }
        )
    mulls = res["mulligans"].astype(int)
    buckets: dict[str, float] = {}
    max_stage = len(policy.ranges)
    for stage in range(max_stage):
        buckets[f"kept {policy.stage_label(stage)}"] = round(100 * float((mulls == stage).mean()), 2)
    buckets[f"kept {policy.stage_label(max_stage)} or fewer"] = round(100 * float((mulls >= max_stage).mean()), 2)

    mana = res["mana"].astype(float)
    return {
        "games": n,
        "milestones": milestones,
        "mana_by_turn": [round(float(x), 3) for x in mana.mean(axis=0)],
        "mana_p25_by_turn": [float(x) for x in np.percentile(mana, 25, axis=0)],
        "mana_p75_by_turn": [float(x) for x in np.percentile(mana, 75, axis=0)],
        "lands_by_turn": [round(float(x), 3) for x in res["lands"].mean(axis=0)],
        "land_drop_pct_by_turn": [round(100 * float(x), 2) for x in res["drop"].mean(axis=0)],
        "mana_spent_by_turn": [round(float(x), 3) for x in res["spent"].mean(axis=0)],
        "colour_screw_pct_by_turn": [round(100 * float(x), 2) for x in (res["cscrew"] > 0).mean(axis=0)],
        "colour_screw_any_pct": round(100 * float(res["cscrew"].any(axis=1).mean()), 2),
        "mulligans_pct": buckets,
        "flood_pct": round(100 * float(res["flooded"].mean()), 2),
        "screw_pct": round(100 * float(res["screwed"].mean()), 2),
        "kill_clock": kill_clock_summary(res, settings),
        "board_limit": board_limit(res),
        "definitions": {
            "mana_available": "most mana producible at the start of the main phase, after the turn's first land drop",
            "colour_screw": "at the start of the main phase, holding a spell whose total cost is affordable but whose coloured pips cannot all be paid (exact matching)",
            "flood": f"by turn {settings.flood_turn}, at least {round(100 * settings.flood_fraction)}% of cards seen (kept hand plus draws) were lands",
            "screw": f"on turn {settings.screw_turn}, {settings.screw_max_lands} or fewer lands on the battlefield after the land drop",
            "percentiles": "over all games; 'never' means the percentile falls among games that never reached the milestone within the horizon",
        },
    }


def board_limit(res: dict) -> dict:
    """How many games reached BOARD_CAP permanents (no more tokens were made
    in them), and the first few of them, numbered from 0."""
    capped = np.flatnonzero(res["board_capped"])
    return {"limit": BOARD_CAP, "games": int(len(capped)), "examples": [int(g) for g in capped[:10]]}


def board_limit_warning(limit: dict, seed: int | None) -> dict | None:
    """The warning for games that reached the board limit, if any did."""
    if not limit["games"]:
        return None
    games = ", ".join(str(g) for g in limit["examples"]) + (" and more" if limit["games"] > len(limit["examples"]) else "")
    one = limit["games"] == 1
    return {
        "kind": "board limit",
        "message": (f"{limit['games']} game{'' if one else 's'} reached {limit['limit']} permanents on the battlefield, the most a "
                    f"game keeps; no more tokens were made in {'it' if one else 'them'}, so a board that kept growing is "
                    f"understated there. Game{'' if one else 's'} {games} (numbered from 0, seed {seed})."),
    }


def card_table(deck: Deck) -> list[dict]:
    rows = []
    for cid, c in enumerate(deck.cards):
        rows.append(
            {
                "name": c.name,
                "qty": deck.counts.get(c.name, 0),
                "commander": cid in deck.commanders,
                "tier": c.tier,
                "role": c.role,
                "mana_value": c.mana_value,
                "behaviour": c.behaviour,
                "notes": list(c.notes),
            }
        )
    rows.sort(key=lambda r: (r["tier"], r["role"], r["name"]))
    return rows


def settings_block(settings: Settings, policy: MulliganPolicy, seed: int, iterations: int) -> dict:
    return {
        "seed": seed,
        "iterations": iterations,
        "horizon_turns": settings.horizon,
        "game": settings.game,
        "on_the_play": settings.on_the_play if settings.game == "two_player" else None,
        "skip_first_draw": settings.skip_first_draw,
        "free_mulligan": settings.free_mulligan,
        "mulligan_policy": policy.describe(),
        "land_policy": LAND_POLICY,
        "cast_policy": CAST_POLICY,
        "combat_policy": COMBAT_POLICY,
        "opponents": settings.opponents,
        "commander_tax": "not modelled (a goldfish never removes the commander)",
        "milestones_are_default": settings.milestones_are_default,
        "land_count_wanted": settings.land_range_text or None,
    }


def build_report(deck: Deck, settings: Settings, policy: MulliganPolicy, res: dict | None, seed: int | None, iterations: int) -> dict:
    report = {
        "tool": {"name": "mtg-goldfish", "version": __version__},
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "credit": SCRYFALL_CREDIT,
        "deck": {
            "name": deck.name,
            "commanders": [deck.cards[c].name for c in deck.commanders],
            "identity": letters_of(deck.identity) or "colourless",
            "library_size": len(deck.library),
        },
        "warnings": [w.as_dict() for w in deck.warnings],
        "unmatched": deck.unmatched,
        "excluded": deck.excluded,
        "static": static_stats(deck),
        "cards": card_table(deck),
    }
    if res is not None:
        report["settings"] = settings_block(settings, policy, seed, iterations)
        report["sim"] = summarise(res, settings, policy)
        warning = board_limit_warning(report["sim"]["board_limit"], seed)
        if warning is not None:
            report["warnings"].append(warning)
    return report
