"""What happened on the way: stalls, stuck cards and the hand by role."""

from __future__ import annotations

from goldfish import engine
from goldfish.cards import roles
from goldfish.check.wording import ROLE_LABEL
from goldfish.config.settings import Settings
from goldfish.deck.model import Deck
from goldfish.report.static import static_stats


def turn_breakdown(res: dict, settings: Settings) -> dict:
    stall = res["stall"]
    H = settings.horizon
    rows = {"something cast": [round(100 * float((stall[:, t] == 0).mean()), 1) for t in range(H)]}
    for code, label in engine.STALL_LABELS.items():
        rows[label] = [round(100 * float((stall[:, t] == code).mean()), 1) for t in range(H)]
    return {
        "by_turn_pct": rows,
        "mana_by_turn": [round(float(x), 2) for x in res["mana"].mean(axis=0)],
        "spent_by_turn": [round(float(x), 2) for x in res["spent"].mean(axis=0)],
        "lands_by_turn": [round(float(x), 2) for x in res["lands"].mean(axis=0)],
        "land_drop_pct_by_turn": [round(100 * float(x), 1) for x in res["drop"].mean(axis=0)],
        "colour_screw_pct_by_turn": [round(100 * float(x), 1) for x in (res["cscrew"] > 0).mean(axis=0)],
        "colour_screw_plan_pct_by_turn": [round(100 * float(x), 1) for x in (res["cscrew_plan"] > 0).mean(axis=0)],
    }


def stuck_cards(deck: Deck, res: dict, focus: int, limit: int | None = None) -> list[dict]:
    rows = []
    for cid, c in enumerate(deck.cards):
        if c.is_land or c.is_mdfc_land or cid in deck.commanders:
            continue
        seen = res["seen"][:, cid]
        cast = res["cast"][:, cid]
        drawn = (seen > 0) & (seen <= focus)
        if not drawn.any():
            continue
        cast_by = (cast > 0) & (cast <= focus)
        stuck = drawn & ~cast_by
        waited = (cast > 0) & (seen > 0)
        rows.append(
            {
                "name": c.name,
                "role": c.role,
                "tier": c.tier,
                "mana_value": c.mana_value,
                "held": c.role in roles.HELD_ROLES,
                "drawn_pct": round(100 * float(drawn.mean()), 1),
                "stuck_pct": round(100 * float(stuck.mean()), 1),
                "cast_when_drawn_pct": round(100 * float(cast_by[drawn].mean()), 1),
                "avg_turns_waiting": round(float((cast[waited] - seen[waited]).mean()), 2) if waited.any() else None,
            }
        )
    rows.sort(key=lambda r: (-r["stuck_pct"], r["name"]))
    return rows[:limit]


def role_table(deck: Deck, res: dict, focus: int) -> list[dict]:
    st = static_stats(deck)
    hand = res["hand_roles"][:, focus - 1, :]
    rows = []
    for i, role in enumerate(engine.ROLES):
        count = st["roles"].get(role, 0)
        if not count:
            continue
        in_hand = hand[:, i]
        rows.append(
            {
                "role": role,
                "label": ROLE_LABEL.get(role, role),
                "count": count,
                "held": role in roles.HELD_ROLES,
                "avg_in_hand": round(float(in_hand.mean()), 2),
                "two_plus_in_hand_pct": round(100 * float((in_hand >= 2).mean()), 1),
            }
        )
    rows.sort(key=lambda r: -r["count"])
    return rows
