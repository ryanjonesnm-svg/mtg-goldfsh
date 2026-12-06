"""What a bracket allows, for the goals that work within one (consistency and
power).

- over_bracket(): when the deck already plays above the bracket aimed for, the
  cuts that bracket's rules require (goldfish.advice.lower), named first.
- speed_room(): how close the deck's speed is to the bracket's limit, worded
  for the goal.
- room_to_add(): the Game Changers the bracket still allows in the deck's
  colours, and two-card combos the deck is one card away from (bracket 3 and
  up). Power only; listed, not simulated."""

from __future__ import annotations

from goldfish.advice.lower import required_cuts
from goldfish.advice.recommendation import recommendation
from goldfish.advice.thresholds import MAX_GAME_CHANGERS_LISTED, MAX_ONE_AWAY, NEAR_LIMIT_SHARE
from goldfish.brackets.criteria import GAME_CHANGER_LIMIT, TOO_FAST_PCT
from goldfish.data.scryfall import CardIndex
from goldfish.data.spellbook import ComboIndex
from goldfish.deck.model import Deck
from goldfish.mana.colours import mask_of

DOING = {"consistency": "Making it more consistent", "power": "Raising its power"}


def over_bracket(deck: Deck, b: dict, found_combos: list, target: int, goal: str) -> dict | None:
    """A warning when the deck plays above the target bracket, with the cuts its rules require."""
    if b["estimate"] <= target:
        return None
    cuts, blockers, rules = required_cuts(deck, b, found_combos, target, lambda cid: (deck.cards[cid].name,))
    detail = (f"The deck plays like at least bracket {b['estimate']} ({b['name']}). {DOING[goal]} within bracket {target} starts with "
              "what the rules there allow: " + " ".join(r["text"] for r in rules if r["cards"]) + " " + " ".join(blockers))
    return recommendation("warning", f"It plays above bracket {target} already", detail.strip(),
                          [deck.cards[c.cid].name for c in cuts], basis="rule")


def _speed_row(b: dict, target: int) -> dict | None:
    sp = b["speed"]
    return next((r for r in sp["rows"] if r["bracket"] == target), None) if sp["measured"] else None


def speed_room(b: dict, target: int, goal: str) -> dict | None:
    """How near the deck's speed is to the target bracket's limit. For
    consistency this is a caution (a more reliable deck also wins early more
    often); for power it is the headroom."""
    row = _speed_row(b, target)
    if row is None:
        return None
    pct, turn = row["win_by_pct"], row["turns"]
    now = f"It wins by T{turn} in {pct:.1f}% of games; at {TOO_FAST_PCT:g}% or more it plays like bracket {target + 1}."
    if row["too_fast"]:
        then = ("A more consistent deck also wins early more often, so these changes can take it further over."
                if goal == "consistency" else
                "Within this bracket, more power can only come as consistency, not speed: ask how to make it more consistent.")
        return recommendation("warning", f"Already faster than bracket {target} allows", f"{now} {then}", basis="measured")
    if pct >= NEAR_LIMIT_SHARE * TOO_FAST_PCT:
        then = ("A more consistent deck also wins early more often, which can take it out of the bracket: check again after "
                "making changes." if goal == "consistency" else
                "Changes that make it faster can take it out of the bracket: check again after making them.")
        return recommendation("info", f"Near the top of bracket {target}'s speed", f"{now} {then}", basis="measured")
    if goal == "consistency":
        return None
    return recommendation("info", f"Room to get faster within bracket {target}",
                          f"It wins by T{turn} in {pct:.1f}% of games, well under the {TOO_FAST_PCT:g}% that would play like bracket "
                          f"{target + 1}.", basis="measured")


def game_changers_in_colours(deck: Deck, index: CardIndex) -> list[str]:
    """Game Changers legal in Commander, inside the deck's colour identity, not
    in the list: the most played (EDHREC rank) first."""
    have = set(deck.counts) | {deck.cards[c].name for c in deck.commanders}
    out = []
    for rec in index.by_name.values():
        if not rec.get("game_changer") or rec.get("legal_commander") != "legal" or rec["name"] in have:
            continue
        if mask_of(rec.get("color_identity") or []) & ~deck.identity:
            continue
        out.append(rec)
    out.sort(key=lambda r: (r.get("edhrec_rank") or 10**9, r["name"]))
    return [r["name"] for r in out]


def one_card_away(deck: Deck, index: CardIndex, combos: ComboIndex) -> list[dict]:
    """Two-card combos that are infinite or win, with one piece in the deck and
    the other legal, in the deck's colours and not in it: the most popular first."""
    keys: dict[str, int] = {}
    for cid, card in enumerate(deck.cards):
        if card.layout == "unmatched" or not (cid in deck.commanders or deck.counts.get(card.name, 0) > 0):
            continue
        keys[card.oracle_id or card.name] = cid
        keys.setdefault(card.name, cid)
    cmd = set(deck.commanders)
    seen, rows = set(), []
    for key in list(keys):
        for combo in combos.by_key.get(key, ()):
            if combo.id in seen or len(combo.pieces) != 2 or not (combo.infinite or combo.win):
                continue
            seen.add(combo.id)
            have = [p for p in combo.pieces if (p.oracle_id and p.oracle_id in keys) or p.name in keys]
            if len(have) != 1:
                continue
            mine = have[0]
            missing = next(p for p in combo.pieces if p is not mine)
            mine_cid = keys.get(mine.oracle_id) if mine.oracle_id in keys else keys.get(mine.name)
            if (mine.must_be_commander and mine_cid not in cmd) or missing.must_be_commander:
                continue
            rec = index.lookup(missing.name).record
            if rec is None or rec.get("legal_commander") != "legal" or mask_of(rec.get("color_identity") or []) & ~deck.identity:
                continue
            rows.append({"add": rec["name"], "with": deck.cards[mine_cid].name, "results": list(combo.results[:3]),
                         "infinite": combo.infinite, "wins": combo.win is not None, "game_changer": bool(rec.get("game_changer")),
                         "url": combo.url, "popularity": combo.popularity})
    rows.sort(key=lambda r: (-r["popularity"], r["add"], r["with"]))
    return rows[:MAX_ONE_AWAY]


def room_to_add(deck: Deck, index: CardIndex, combos: ComboIndex | None, b: dict, target: int) -> tuple[list[dict], dict, list[dict]]:
    """The Game Changers and two-card combos the target bracket still allows,
    as recommendations, with the Game Changer count and the combos found."""
    recs = []
    limit = GAME_CHANGER_LIMIT.get(target)
    have = len(b["game_changers"])
    room = None if limit is None else max(0, limit - have)
    options = game_changers_in_colours(deck, index) if room is None or room > 0 else []
    gc = {"limit": limit, "have": have, "room": room, "options": options}
    if options:
        title = (f"Room for {room} more Game Changer{'s' if room != 1 else ''} in bracket {target}" if room is not None
                 else f"Bracket {target} has no limit on Game Changers")
        shown = options[:MAX_GAME_CHANGERS_LISTED]
        more = f" The {len(shown)} most played are listed." if len(options) > len(shown) else ""
        recs.append(recommendation("add", title, f"{len(options)} Game Changers are legal in your colours and not in the list.{more} "
                                   "Which suits your plan is yours to judge; none of them was played here.", shown,
                                   basis="not simulated"))
    away: list[dict] = []
    if target >= 3 and combos is not None:
        away = one_card_away(deck, index, combos)
        if away:
            gc_full = room == 0
            shown = [r for r in away if not (gc_full and r["game_changer"])]
            if shown:
                note = (" Bracket 3 allows two-card infinite combos only when they are not ready early in the game (by T6 in "
                        f"{TOO_FAST_PCT:g}% of games or more counts as early here)." if target == 3 else "")
                recs.append(recommendation(
                    "add", "Two-card combos one card away",
                    "Adding one card completes each of these (Commander Spellbook): "
                    + "; ".join(f"{r['add']} with your {r['with']} ({', '.join(r['results'][:2])})" for r in shown) + "." + note
                    + " None of them was played here.",
                    [r["add"] for r in shown], basis="not simulated"))
    return recs, gc, away
