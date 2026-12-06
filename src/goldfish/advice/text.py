"""The advice as plain text, printed before the deck check."""

from __future__ import annotations

from goldfish.advice.measures import all_metrics, change_text

TAG = {"cut": "[CUT]    ", "swap": "[SWAP]   ", "add": "[ADD]    ", "result": "[RESULT] ", "warning": "[WARNING]", "info": "[INFO]   ",
       "keep": "[KEEP]   "}


def _target_line(a: dict) -> str:
    if a["goal"] == "lower":
        return f"aiming for bracket {a['target_bracket']} ({a['target_name']}): {a['target_reason']}"
    if a["goal"] in ("consistency", "power"):
        up = a["goal"] == "power" and a["target_bracket"] > a["scorecard"]["bracket"]["estimate"]
        return f"{'up to' if up else 'within'} bracket {a['target_bracket']} ({a['target_name']}): {a['target_reason']}"
    return ""


def _swap_lines(rows: list[dict], games: int, how: str) -> list[str]:
    if not rows:
        return []
    out = [f"Cards measured one at a time ({how}, {games} games each, change against your list):"]
    for r in rows:
        moved = [change_text(m) for m in all_metrics(r["measures"]) if m["effect"] != 0]
        why = f" [{r['why_measured']}]" if r.get("why_measured") else f" [in hand, not cast, in {r['stuck_pct']:.1f}% of games]"
        partly = "" if r.get("fully_read", True) else " (text partly read: only what the simulator models of it is measured)"
        out.append(f"  {r['card']}{why}{partly}")
        out.append("      " + ("; ".join(moved) if moved else "no measure moved outside its 95% interval"))
        if r.get("dead_weight"):
            out.append("      nothing got worse without it")
    return out


def render_advice_text(a: dict) -> str:
    head = f"{a['question'].upper()} {a['label']}"
    out = [head, "=" * len(head)]
    if line := _target_line(a):
        out.append(line[0].upper() + line[1:])
    out.append("")
    out.append("Where the deck is now:")
    out.extend(f"  {x}" for x in a["scorecard"]["lines"])
    out.append("")
    out.append("Recommendations:")
    for r in a["recommendations"]:
        out.append(f"  {TAG[r['kind']]} {r['title']}  ({r['basis_text']})")
        out.append(f"      {r['detail']}")
        if r["cards"] and r["kind"] in ("cut", "swap", "add"):
            out.append(f"      Cards: {', '.join(r['cards'])}")
    if not a["recommendations"]:
        out.append("  Nothing to change that the tool can see.")
    out.append("")
    if a["goal"] == "lower":
        out.extend(_swap_lines(a["swaps"], a["swap_games"], "each cut for a plain card of the same job"))
        plan = a.get("plan")
        if plan:
            out.append("")
            out.append(f"Cut list, played together ({plan['games']} games, {plan['rounds']} list{'s' if plan['rounds'] > 1 else ''} tried):")
            for c in plan["cuts"]:
                tag = "rule " if c["rule"] else "speed"
                out.append(f"  {tag}  {c['card']} -> {c['replaced_by']}: {c['why']}")
        out.append("")
    elif a["goal"] in ("consistency", "power"):
        out.extend(_swap_lines(a["swaps"], a["swap_games"], "each cut for a blank card of the same cost"))
        if a["swaps"]:
            out.append("")
    out.append("How this was worked out:")
    out.extend(f"  - {m}" for m in a["method"])
    out.append(f"  - Seed {a['seed']}: run again with it to get the same numbers.")
    return "\n".join(out)
