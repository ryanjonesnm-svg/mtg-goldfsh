"""Paired comparison of two decks over the same shuffles."""

from __future__ import annotations

import math
from collections import Counter

import numpy as np

from goldfish.config.settings import Settings
from goldfish.deck.model import Deck
from goldfish.engine.mulligan import MulliganPolicy

Z95 = 1.96


def align(a: Deck, b: Deck):
    ca = Counter(a.cards[c].name for c in a.library)
    cb = Counter(b.cards[c].name for c in b.library)
    shared_names = sorted(set(ca) & set(cb))
    slots_a: list[int] = []
    slots_b: list[int] = []
    for name in shared_names:
        k = min(ca[name], cb[name])
        slots_a += [a.cid(name)] * k
        slots_b += [b.cid(name)] * k

    def rest(deck: Deck, mine: Counter, other: Counter):
        out = []
        for name, n in mine.items():
            extra = n - min(n, other.get(name, 0))
            out += [deck.cid(name)] * extra
        out.sort(key=lambda c: (not (deck.cards[c].is_land or deck.cards[c].is_mdfc_land), deck.cards[c].mana_value, deck.cards[c].name))
        return out

    only_a = rest(a, ca, cb)
    only_b = rest(b, cb, ca)
    paired = len(only_a) == len(only_b)
    diff = {
        "only_in_a": sorted(Counter(a.cards[c].name for c in only_a).items()),
        "only_in_b": sorted(Counter(b.cards[c].name for c in only_b).items()),
        "commanders_a": [a.cards[c].name for c in a.commanders],
        "commanders_b": [b.cards[c].name for c in b.commanders],
        "shared_slots": len(slots_a),
    }
    return slots_a + only_a, slots_b + only_b, paired, diff


def _diff(xa: np.ndarray, xb: np.ndarray, paired: bool):
    xa = xa.astype(float)
    xb = xb.astype(float)
    n = len(xa)
    if paired:
        d = xb - xa
        se = d.std(ddof=1) / math.sqrt(n) if n > 1 else 0.0
    else:
        se = math.sqrt(xa.var(ddof=1) / n + xb.var(ddof=1) / n) if n > 1 else 0.0
    return float(xb.mean() - xa.mean()), Z95 * se


def paired_metric(name, xa, xb, paired, unit="", scale=1.0, digits=2):
    d, ci = _diff(xa, xb, paired)
    d, ci = float(d), float(ci)
    return {
        "metric": name,
        "a": round(float(xa.mean()) * scale, digits),
        "b": round(float(xb.mean()) * scale, digits),
        "diff": round(d * scale, digits),
        "ci95": round(ci * scale, digits),
        "digits": digits,
        "unit": unit,
        "significant": bool(abs(d) > ci),
    }


def compare_results(ra: dict, rb: dict, settings: Settings, paired: bool, policy: MulliganPolicy) -> dict:
    H = settings.horizon
    out_ms = []
    for k, ms in enumerate(settings.milestones):
        ta = ra["milestones"][:, k].astype(int)
        tb = rb["milestones"][:, k].astype(int)
        ea = np.where(ta > 0, ta, H + 1)
        eb = np.where(tb > 0, tb, H + 1)
        row = {
            "id": ms.id,
            "label": ms.label,
            "reached": paired_metric("reached within horizon", ta > 0, tb > 0, paired, "%", 100, 2),
            "turn": paired_metric(f"turn reached (never counted as {H + 1})", ea, eb, paired, "turns", 1, 2),
        }
        if paired:
            row["per_game"] = {
                "b_earlier_pct": round(100 * float((eb < ea).mean()), 1),
                "same_pct": round(100 * float((eb == ea).mean()), 1),
                "b_later_pct": round(100 * float((eb > ea).mean()), 1),
            }
        out_ms.append(row)

    deck_rows = []
    for t in sorted({2, 4, 6, 8, H}):
        if t <= H:
            deck_rows.append(paired_metric(f"mana available T{t}", ra["mana"][:, t - 1], rb["mana"][:, t - 1], paired, "mana"))
    st = settings.screw_turn
    deck_rows.append(paired_metric(f"land drops made by T{st}", ra["drop"][:, :st].sum(axis=1), rb["drop"][:, :st].sum(axis=1), paired, "lands"))
    deck_rows.append(paired_metric("mana spent over horizon", ra["spent"].sum(axis=1), rb["spent"].sum(axis=1), paired, "mana"))
    deck_rows.append(paired_metric("colour screw on any turn", ra["cscrew"].any(axis=1), rb["cscrew"].any(axis=1), paired, "%", 100, 2))
    deck_rows.append(paired_metric("flood", ra["flooded"], rb["flooded"], paired, "%", 100, 2))
    deck_rows.append(paired_metric("screw", ra["screwed"], rb["screwed"], paired, "%", 100, 2))
    ka, kb = ra["kill"].astype(int), rb["kill"].astype(int)
    deck_rows.append(paired_metric("every opponent out within horizon", ka > 0, kb > 0, paired, "%", 100, 2))
    deck_rows.append(paired_metric(f"turn every opponent out (never counted as {H + 1})", np.where(ka > 0, ka, H + 1),
                                   np.where(kb > 0, kb, H + 1), paired, "turns", 1, 2))
    costly = 1 if settings.free_mulligan else 0
    deck_rows.append(
        paired_metric("mulligan that cost a card", ra["mulligans"] > costly, rb["mulligans"] > costly, paired, "%", 100, 2)
    )
    return {"paired": paired, "milestones": out_ms, "deck": deck_rows}
