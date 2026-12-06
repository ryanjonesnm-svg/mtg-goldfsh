"""Lowering the power level: what to cut to bring the deck down to a bracket.

1. The bracket rules (Wizards' criteria, goldfish.brackets): Game Changers
   past the bracket's limit, mass land denial (brackets 1 to 3), extra turns
   (bracket 1) and two-card infinite combos (brackets 1 and 2: one piece of
   each). These cuts are required. The commander is never cut; a rule the
   commander breaks itself is reported as something no cut can fix.
2. Speed. The cards likely to speed the deck up (Game Changers, combo pieces,
   then the cards most often in hand early in the games it wins soonest) are
   each cut alone over the base run's shuffles, and the change in how soon
   the deck wins is measured.
3. The cut list: the required cuts, then the cards measured to slow the deck
   most, played together over the same shuffles until the deck wins no faster
   than the target bracket allows (at most MAX_PLAN_ROUNDS lists). Its result
   is a bracket estimate of the cut deck, measured, not added up.

The player's own milestone cards are cut only when a rule requires it."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from goldfish import brackets
from goldfish.advice.goals import target_bracket
from goldfish.advice.measures import change_text, measure
from goldfish.advice.recommendation import recommendation
from goldfish.advice.swaps import Replacements, Swap, play
from goldfish.advice.thresholds import (
    EARLY_HAND_TURN,
    MAX_LOWER_SWAPS,
    MAX_PLAN_ROUNDS,
    MAX_SPEED_CUTS,
    MIN_GROUP_GAMES,
    PLAN_GAMES,
    SPEED_MARGIN_PP,
    SWAP_GAMES,
)
from goldfish.brackets.criteria import GAME_CHANGER_LIMIT, MIN_TURNS, TOO_FAST_PCT
from goldfish.brackets.speed import EARLY_TURN
from goldfish.cards import roles
from goldfish.cards.fidelity import FULL, text_read
from goldfish.check.run import CheckRun
from goldfish.data.scryfall import CardIndex
from goldfish.data.spellbook import Combo
from goldfish.deck.model import Deck


@dataclass
class Cut:
    cid: int
    why: str
    rule: bool  # required by the bracket rules; otherwise cut for speed


def piece_cid(deck: Deck, piece) -> int | None:
    """The deck's card for a Commander Spellbook combo piece: by oracle id, then by name."""
    if piece.oracle_id:
        for cid, c in enumerate(deck.cards):
            if c.oracle_id == piece.oracle_id and c.layout != "unmatched":
                return cid
    return deck.cid(piece.name)


def _present(deck: Deck, cid: int) -> bool:
    return cid in deck.commanders or deck.counts.get(deck.cards[cid].name, 0) > 0


def _names(deck: Deck, cids) -> list[str]:
    return [deck.cards[c].name for c in cids]


def required_cuts(deck: Deck, b: dict, combos: list[Combo], target: int, rank) -> tuple[list[Cut], list[str], list[dict]]:
    """The cuts the bracket rules require for `target`, the rules no cut can
    meet (the commander breaks them), and one row per rule for the report.
    b is the check's bracket section; rank(cid) orders cards when there is a
    choice of which to cut (smallest first)."""
    cmd = set(deck.commanders)
    by_name = {c.name: cid for cid, c in enumerate(deck.cards)}
    cuts: dict[int, Cut] = {}
    blockers: list[str] = []
    rules: list[dict] = []

    limit = GAME_CHANGER_LIMIT.get(target)
    gcs = [by_name[n] for n in b["game_changers"] if n in by_name]
    if limit is not None and len(gcs) > limit:
        mine = [c for c in gcs if c in cmd]
        others = sorted((c for c in gcs if c not in cmd), key=rank)
        chosen = others[: len(gcs) - limit]
        allows = f"allows up to {limit}" if limit else "allows none"
        for c in chosen:
            cuts.setdefault(c, Cut(c, f"Game Changer: bracket {target} {allows}", True))
        if len(mine) > limit:
            blockers.append(f"Your commander ({', '.join(_names(deck, mine))}) is a Game Changer and bracket {target} {allows}: "
                            "no cut can fix that.")
        kept = [c for c in others if c not in chosen]
        rules.append({"area": "game_changers", "cards": _names(deck, chosen),
                      "text": f"{len(gcs)} Game Changer{'s' if len(gcs) > 1 else ''}; bracket {target} {allows}"
                              + (f", so cut {len(chosen)}" if chosen else "")
                              + (f" (the ones measured to speed the deck most; {', '.join(_names(deck, kept))} can stay)" if kept else "")
                              + "."})
    if target <= 3 and b["mass_land_denial"]:
        cut_names = []
        for row in b["mass_land_denial"]:
            cid = by_name.get(row["card"])
            if cid is None:
                continue
            if cid in cmd:
                blockers.append(f"Your commander {row['card']} is mass land denial ({row['why']}), which brackets 1 to 3 do not allow.")
                continue
            cuts.setdefault(cid, Cut(cid, f"mass land denial ({row['why']}): brackets 1 to 3 allow none", True))
            cut_names.append(row["card"])
        rules.append({"area": "mass_land_denial", "cards": cut_names, "text": "Mass land denial: brackets 1 to 3 allow none."})
    if target == 1 and b["extra_turns"]:
        cut_names = []
        for name in b["extra_turns"]:
            cid = by_name.get(name)
            if cid is None:
                continue
            if cid in cmd:
                blockers.append(f"Your commander {name} takes extra turns, which bracket 1 does not allow.")
                continue
            cuts.setdefault(cid, Cut(cid, "extra turns: bracket 1 allows none", True))
            cut_names.append(name)
        rules.append({"area": "extra_turns", "cards": cut_names, "text": "Extra-turn cards: bracket 1 allows none."})
    rules.extend(_combo_cuts(deck, combos, target, rank, cuts, blockers))
    return list(cuts.values()), blockers, rules


def _combo_cuts(deck: Deck, combos: list[Combo], target: int, rank, cuts: dict[int, Cut], blockers: list[str]) -> list[dict]:
    """Break up each two-card infinite combo (brackets 1 and 2) and each combo
    whose result is mass land denial (brackets 1 to 3) by cutting one piece:
    the one in the most such combos, else the one measured to speed the deck most."""
    cmd = set(deck.commanders)
    relevant = [c for c in combos if (c.infinite and target <= 2) or (c.mld and target <= 3)]
    if not relevant:
        return []
    pieces = {c.id: [piece_cid(deck, p) for p in c.pieces] for c in relevant}
    count: dict[int, int] = {}
    for cids in pieces.values():
        for cid in cids:
            if cid is not None:
                count[cid] = count.get(cid, 0) + 1
    broken = []
    for combo in relevant:
        cids = pieces[combo.id]
        if None in cids:
            continue
        name = " + ".join(combo.cards)
        if any(c in cuts for c in cids):
            broken.append(name)
            continue
        options = [c for c in cids if c not in cmd]
        if not options:
            blockers.append(f"{name} is made of your commanders alone, which bracket {target} does not allow.")
            continue
        pick = min(options, key=lambda c: (-count[c], rank(c)))
        what = "a two-card infinite combo" if combo.infinite and target <= 2 else "a combo whose result is mass land denial"
        cuts[pick] = Cut(pick, f"breaks up {name}, {what}", True)
        broken.append(name)
    allows = "brackets 1 and 2 allow no two-card infinite combos" if target <= 2 else "brackets 1 to 3 allow no mass land denial"
    return [{"area": "combos", "cards": sorted({deck.cards[c.cid].name for c in cuts.values() if c.why.startswith("breaks up")}),
             "text": f"Two-card combos ({', '.join(broken)}): {allows}, so one piece of each goes."}]


def linked_to_fast_wins(deck: Deck, run: CheckRun, skip: set[int]) -> list[tuple[int, float]]:
    """Cards ranked by how much sooner the deck wins in games where the card
    was in hand by EARLY_HAND_TURN than in games where it was not. Only a way
    to pick cards worth measuring: it is not a measurement of cause."""
    first = brackets.first_win_turns(run.base, run.settings.milestones)
    if first is None:
        return []
    turns = np.minimum(first, run.settings.horizon + 1).astype(float)
    seen = run.base["seen"]
    rows = []
    for cid, c in enumerate(deck.cards):
        if cid in skip or c.is_land or c.role == roles.UNMATCHED or cid not in deck.library:
            continue
        early = (seen[:, cid] > 0) & (seen[:, cid] <= EARLY_HAND_TURN)
        k = int(early.sum())
        if k < MIN_GROUP_GAMES or len(early) - k < MIN_GROUP_GAMES:
            continue
        lift = float(turns[~early].mean() - turns[early].mean())
        if lift > 0:
            rows.append((cid, lift))
    rows.sort(key=lambda r: (-r[1], deck.cards[r[0]].name))
    return rows


def _candidates(deck: Deck, run: CheckRun, target: int, protected: set[int]) -> list[tuple[int, str]]:
    """The cards measured one at a time: Game Changers and combo pieces first
    (the rules may need them cut), then the cards most linked to fast wins."""
    cmd = set(deck.commanders)
    b = run.report["check"]["bracket"]
    by_name = {c.name: cid for cid, c in enumerate(deck.cards)}
    picks: dict[int, str] = {}

    def ok(cid):
        return cid is not None and cid not in cmd and cid in deck.library and deck.cards[cid].role != roles.UNMATCHED

    for name in b["game_changers"]:
        if ok(by_name.get(name)):
            picks.setdefault(by_name[name], "a Game Changer")
    if target <= 3:
        for combo in run.combos:
            if combo.infinite:
                for p in combo.pieces:
                    cid = piece_cid(deck, p)
                    if ok(cid):
                        picks.setdefault(cid, "a piece of a two-card infinite combo")
    for cid, lift in linked_to_fast_wins(deck, run, cmd | protected | set(picks)):
        picks.setdefault(cid, f"in games where it is in hand by T{EARLY_HAND_TURN}, the deck wins {lift:.1f} turns sooner on average")
    return list(picks.items())[:MAX_LOWER_SWAPS]


def _state(sp: dict, early: dict, target: int) -> dict:
    """How the deck's speed stands against the target bracket."""
    row = next((r for r in sp["rows"] if r["bracket"] == target), None) if sp.get("measured") else None
    over = []
    if row and row["too_fast"]:
        over.append("win")
    if target == 3 and early.get("too_early"):
        over.append("early")
    return {"turn": row["turns"] if row else None, "win_by_pct": row["win_by_pct"] if row else None,
            "early_pct": early["pct"] if early.get("measured") else None, "over": over, "limit_pct": TOO_FAST_PCT}


def _slowing(m: dict | None, binding: list[str]) -> float:
    """How much cutting a card slows the deck on the measures that are too
    fast: points of games fewer, counting only changes that count (goldfish.advice.measures)."""
    if m is None:
        return 0.0
    total = 0.0
    keys = [k for k, b in (("win_by", "win"), ("early_combo", "early")) if b in binding] or ["win_by"]
    for k in keys:
        x = m.get(k)
        if x and x["effect"] < 0:
            total -= x["diff"]
    if not total and (x := m.get("win_turn")) and x["effect"] < 0:
        total = x["diff"] / 100  # slower on average only: ranks below any card that moves the bracket measure
    return total


class _Planner:
    """Plays cut lists until one meets the target bracket's speed."""

    def __init__(self, run: CheckRun, deck: Deck, repl: Replacements, target: int, workers, say):
        self.run, self.deck, self.repl, self.target = run, deck, repl, target
        self.workers, self.say = workers, say
        self.n = min(run.settings.iterations, PLAN_GAMES)
        self.limit_turn = MIN_TURNS.get(target)

    def play(self, cuts: list[Cut]) -> dict:
        settings = self.run.settings
        swap = Swap("cut list", [c.cid for c in cuts], [self.repl.for_card(c.cid) for c in cuts])
        ((variant, res),) = play(self.deck, settings, [swap], self.n, self.workers, self.say, "Playing the cut list")
        sp = brackets.speed(res, settings.milestones)
        early = brackets.early_infinite(res, settings.milestones)
        remaining = [c for c in self.run.combos if all(cid is not None and _present(variant, cid)
                                                       for cid in (piece_cid(self.deck, p) for p in c.pieces))]
        est = brackets.estimate(brackets.content(variant, remaining), sp, settings.bracket, None, early)
        return {"state": _state(sp, early, self.target), "estimate": est,
                "measures": measure(self.run.base, res, settings, self.n, self.limit_turn), "swap": swap}


def _add_speed_cuts(cuts: list[Cut], state: dict, measured: dict[int, dict], protected: set[int], deck: Deck) -> list[Cut]:
    """Speed cuts to add, the biggest measured slowing first, until the
    measures that are too fast look under the limit by SPEED_MARGIN_PP."""
    binding = state["over"]
    taken = {c.cid for c in cuts}
    speed_cuts = sum(1 for c in cuts if not c.rule)
    pool = sorted((cid for cid in measured if cid not in taken and cid not in protected and _slowing(measured[cid], binding) > 0),
                  key=lambda cid: (-_slowing(measured[cid], binding), deck.cards[cid].name))
    predicted = {"win": state["win_by_pct"], "early": state["early_pct"]}
    key = {"win": "win_by", "early": "early_combo"}
    added = []
    for cid in pool:
        if speed_cuts + len(added) >= MAX_SPEED_CUTS:
            break
        if all(predicted[b] is None or predicted[b] < TOO_FAST_PCT - SPEED_MARGIN_PP for b in binding):
            break
        m = measured[cid]
        for b in binding:
            x = m.get(key[b])
            if predicted[b] is not None and x and x["effect"] < 0:
                predicted[b] += x["diff"]
        effect = m.get("win_by") or m.get("win_turn")
        added.append(Cut(cid, "measured to speed the deck up" + (f" ({change_text(effect)})" if effect else ""), False))
    cuts.extend(added)
    return added


def lower(run: CheckRun, deck: Deck, index: CardIndex, workers, say, measured: bool) -> dict:
    ck = run.report["check"]
    b = ck["bracket"]
    settings = run.settings
    target, target_why = target_bracket("lower", settings.goal_bracket, settings.bracket, b["estimate"])
    limit_turn = MIN_TURNS.get(target)
    before = _state(b["speed"], b["early_combos"], target)
    plan_names = {nm for m in settings.milestones if not m.auto for nm in m.cards}
    protected = {cid for cid, c in enumerate(deck.cards) if c.name in plan_names}
    repl = Replacements(deck, index, "like")

    swap_rows, by_cid = [], {}
    n_swap = min(settings.iterations, SWAP_GAMES)
    if measured:
        cands = _candidates(deck, run, target, protected)
        swaps = [Swap(f"cut {deck.cards[cid].name}", [cid], [repl.for_card(cid)]) for cid, _ in cands]
        results = play(deck, settings, swaps, n_swap, workers, say, "Measuring what each card adds to the deck's speed")
        for (cid, why), swap, (_, res) in zip(cands, swaps, results):
            m = measure(run.base, res, settings, n_swap, limit_turn)
            by_cid[cid] = m
            swap_rows.append({"card": deck.cards[cid].name, "why_measured": why, "replaced_by": swap.add[0].name, "measures": m,
                              "milestone_card": cid in protected, "slows": round(_slowing(m, before["over"]), 3),
                              "fully_read": text_read(deck.cards[cid]) == FULL})
        swap_rows.sort(key=lambda r: (-r["slows"], r["card"]))

    def rank(cid):
        return (0 if cid in by_cid else 1, -_slowing(by_cid.get(cid), before["over"]), deck.cards[cid].name)

    cuts, blockers, rules = required_cuts(deck, b, run.combos, target, rank)
    plan = None
    if measured and (cuts or before["over"]):
        plan = _plan(run, deck, repl, cuts, by_cid, protected, target, before, workers, say)
    out = {
        "target_bracket": target,
        "target_name": brackets.BRACKET_NAMES[target],
        "target_reason": target_why,
        "speed_turn": limit_turn,
        "before": before,
        "rules": rules,
        "blockers": blockers,
        "swaps": swap_rows,
        "swap_games": n_swap if swap_rows else 0,
        "plan": plan,
        "measured": measured,
    }
    out["recommendations"] = _recommendations(out, b, cuts, plan_names)
    return out


def _plan(run, deck, repl, cuts, by_cid, protected, target, before, workers, say) -> dict | None:
    planner = _Planner(run, deck, repl, target, workers, say)
    cuts = list(cuts)
    played, state, rounds = None, before, 0
    if cuts:
        played, rounds = planner.play(cuts), 1
        state = played["state"]
    while state["over"] and rounds < MAX_PLAN_ROUNDS:
        if not _add_speed_cuts(cuts, state, by_cid, protected, deck):
            break
        played, rounds = planner.play(cuts), rounds + 1
        state = played["state"]
    if played is None:
        return None
    est = played["estimate"]
    return {
        "cuts": [{"card": deck.cards[c.cid].name, "why": c.why, "rule": c.rule, "replaced_by": a.name,
                  "milestone_card": c.cid in protected} for c, a in zip(cuts, played["swap"].add)],
        "games": planner.n,
        "rounds": rounds,
        "after": state,
        "estimate": est["estimate"],
        "estimate_name": est["name"],
        "estimate_reasons": [r["text"] for r in est["reasons"]],
        "meets_target": not state["over"] and est["estimate"] <= target,
        "measures": played["measures"],
    }


def _recommendations(out: dict, b: dict, cuts: list[Cut], plan_names: set[str]) -> list[dict]:
    target, plan, before = out["target_bracket"], out["plan"], out["before"]
    recs = []
    turn = out["speed_turn"]
    if b["estimate"] <= target and not before["over"]:
        recs.append(recommendation("info", f"It already plays like bracket {b['estimate']} ({b['name']})",
                                   f"Nothing the tool can see puts it above bracket {target}.", basis="rule"))
        fastest = [r for r in out["swaps"] if r["slows"] > 0 and not r["milestone_card"]][:3]
        if fastest:
            recs.append(recommendation(
                "cut", "If you want it slower still",
                "These were measured to speed it up most: " + "; ".join(
                    f"{r['card']} ({change_text(r['measures'].get('win_by') or r['measures']['win_turn'])})" for r in fastest)
                + ". Each was cut alone; cutting several slows it more, but not by their sum.",
                [r["card"] for r in fastest], basis="measured"))
    for blocker in out["blockers"]:
        recs.append(recommendation("warning", "A rule no cut can meet", blocker, basis="rule"))
    for rule in out["rules"]:
        if rule["cards"]:
            recs.append(recommendation("cut", f"Cut for bracket {target}'s rules", rule["text"], rule["cards"], basis="rule"))
    speed_cuts = [c for c in (plan["cuts"] if plan else []) if not c["rule"]]
    if speed_cuts:
        recs.append(recommendation("cut", f"Cut for speed: bracket {target} wins no sooner than T{turn} in most games",
                                   "Each of these was measured alone to make the deck win later: "
                                   + "; ".join(f"{c['card']} ({c['why']})" for c in speed_cuts) + ".",
                                   [c["card"] for c in speed_cuts], basis="measured"))
    if plan:
        recs.append(_plan_result(plan, before, target, turn))
    elif before["over"] and not out["measured"]:
        recs.append(recommendation("warning", f"Too fast for bracket {target}", "The deck wins sooner than the bracket allows, and the "
                                   "measurements that pick cards to cut were switched off.", basis="check"))
    if plan or cuts:
        mine = sorted(plan_names & {c["card"] for c in (plan["cuts"] if plan else [])})
        detail = ("Put in cards that do the same job less efficiently: ramp that costs more or enters tapped, card draw that is "
                  "slower, threats without a Game Changer's punch. The cut list was played with plain test cards in the cut cards' "
                  "slots (a 2 mana rock for ramp, a draw two for card draw, a basic for a land, a blank spell of the same mana value "
                  "for anything else), so a real card in each slot slows the deck a little less than measured.")
        if mine:
            detail += f" The bracket rules also cut {', '.join(mine)}, which your milestones use: change those milestones too."
        recs.append(recommendation("info", "What to put in their place", detail, basis="not simulated"))
    return recs


def _plan_result(plan: dict, before: dict, target: int, turn: int | None) -> dict:
    after = plan["after"]
    parts = [f"Played together over the same {plan['games']} games, the {len(plan['cuts'])} cuts make the deck play like bracket "
             f"{plan['estimate']} ({plan['estimate_name']})."]
    if turn and before["win_by_pct"] is not None and after["win_by_pct"] is not None:
        parts.append(f"It wins by T{turn} in {after['win_by_pct']:.1f}% of games, down from {before['win_by_pct']:.1f}% "
                     f"({TOO_FAST_PCT:g}% or more is too fast for bracket {target}).")
    if target == 3 and before["early_pct"] is not None and after["early_pct"] is not None:
        parts.append(f"An infinite combo is ready by T{EARLY_TURN} in {after['early_pct']:.1f}% of games, down from "
                     f"{before['early_pct']:.1f}%.")
    if m := plan["measures"].get("win_turn"):
        text = change_text(m)
        parts.append(text[0].upper() + text[1:] + ".")
    if plan["meets_target"]:
        return recommendation("result", f"With these cuts it fits bracket {target}", " ".join(parts), basis="measured")
    left = []
    if after["over"]:
        left.append("it still wins too soon")
    if plan["estimate"] > target:
        left.extend(plan["estimate_reasons"][:2])
    parts.append("Not there yet: " + "; ".join(left) + ". Cut more of the cards measured below, or win in a slower way "
                 "(a later finisher, fewer tutors for it).")
    return recommendation("warning", f"These cuts are not enough for bracket {target}", " ".join(parts), basis="measured")
