"""The deck check as plain text."""

from __future__ import annotations

from goldfish.cards import roles
from goldfish.check.thresholds import MEANINGFUL_PP
from goldfish.data.spellbook import CREDIT as SPELLBOOK_CREDIT

SEVERITY_TAG = {"problem": "[PROBLEM]", "warning": "[WARNING]", "info": "[INFO]   ", "ok": "[OK]     "}


def render_bracket_text(b: dict) -> list[str]:
    """The BRACKET section: the estimate, why, the speed table and the combos."""
    out = ["BRACKET", "-------", b["headline"]]
    for r in b["reasons"]:
        out.append(f"  bracket {r['bracket']}+  {r['text']}")
        if r["cards"]:
            shown = r["cards"][:12]
            more = f" and {len(r['cards']) - len(shown)} more" if len(r["cards"]) > len(shown) else ""
            out.append("      " + "; ".join(shown) + more)
    if not b["reasons"]:
        out.append("  Nothing in the list or its speed pushes it above bracket 1.")
    out.extend(_speed_lines(b["speed"]))
    early = b.get("early_combos") or {}
    if early.get("measured"):
        flag = "early" if early["too_early"] else "fine"
        out.append(f"  Infinite combos ready by T{early['turn']} in {early['pct']:.1f}% of games (early at "
                   f"{early['too_fast_pct']:g}%+)  {flag}")
    out.extend(_combo_lines(b["combos"]))
    for n in b["notes"]:
        out.append(f"  Note: {n}")
    if b.get("combos_checked"):
        out.append(f"  {SPELLBOOK_CREDIT}")
    out.append("")
    return out


def _speed_lines(sp: dict) -> list[str]:
    if not sp["measured"]:
        return []
    ways = "a marked win, a combo that wins" + (" or the kill clock" if sp.get("kill_clock") else "")
    out = [f"  Speed (first win by {ways}; too fast at {sp['too_fast_pct']:g}%+ of games):"]
    for row in sp["rows"]:
        flag = "too fast" if row["too_fast"] else "fine"
        out.append(f"    bracket {row['bracket']}: win by T{row['turns']} in {row['win_by_pct']:5.1f}% of games  {flag}")
    return out


def _combo_kind(c: dict) -> str:
    kind = "infinite" if c["infinite"] else "not infinite"
    if c["win"]:
        kind += ", wins" if c["win"] == "all" else ", one opponent loses"
    return kind


def _combo_lines(combos: list[dict]) -> list[str]:
    if not combos:
        return []
    out = [f"  Two-card combos in the list ({len(combos)}):"]
    for c in [c for c in combos if c.get("simulated")] + [c for c in combos if not c.get("simulated")]:
        sim = "simulated" if c.get("simulated") else "not simulated"
        held = f", {' and '.join(c['held_in_hand'])} held in hand" if c.get("held_in_hand") else ""
        out.append(f"    {' + '.join(c['cards'])} [{_combo_kind(c)}; {sim}{held}; Spellbook tag {c['tag_name']}] {c['url']}")
        if c.get("simulated"):
            out.append(f"      ready in {c['ready_pct']:.1f}% of games, by T6 in {c['ready_by_turn_6_pct']:.1f}%")
            for text in c["checked"]:
                out.append(f"      checked: {text}")
            for text in c["assumed"]:
                out.append(f"      assumed: {text}")
            for text in c["unmodelled"]:
                out.append(f"      not simulated, assumed met: {text}")
    return out


def render_check_text(report: dict) -> str:
    ck = report["check"]
    s = report["settings"]
    out = [f"Deck check: {report['deck']['name']}", "=" * (12 + len(report["deck"]["name"]))]
    out.append(f"Seed {s['seed']} | {s['iterations']} games | horizon {s['horizon_turns']} | on track means reached by the target turn in {ck['on_track_pct']:g}%+ of games ({ck['on_track_basis']})")
    out.append("")
    out.extend(render_bracket_text(ck["bracket"]))
    out.append(ck["verdict"]["headline"])
    out.append(f"The diagnosis below looks at T{ck['focus_turn']}: {ck['focus_reason']}.")
    out.append("")
    out.append("MILESTONES")
    out.append("----------")
    for m in ck["milestones"]:
        bar_text = (f"{ck['on_track_pct']:g}% of games by T{m['turn_at_bar']}" if m["turn_at_bar"]
                    else f"under {ck['on_track_pct']:g}% of games within the horizon")
        if m["target_turn"]:
            tag = "on track " if m["on_track"] else "OFF TRACK"
            start = (f" (target {m['target_text']}; by T{m['target_from']}: {m['by_from_pct']:.1f}%)"
                     if m.get("target_from") else "")
            out.append(f"  {tag}  {m['label']}: by T{m['target_turn']} in {m['by_target_pct']:.1f}% of games{start} "
                       f"({m['gap_pp']:+.1f} vs the bar); {bar_text}")
        else:
            out.append(f"  no target  {m['label']}: {bar_text}")
    out.append("")
    out.append("FINDINGS")
    out.append("--------")
    for f in ck["findings"]:
        out.append(f"{SEVERITY_TAG[f['severity']]} {f['title']}")
        out.append(f"    {f['detail']}")
        for e in f["evidence"]:
            out.append(f"      - {e}")
        if f["threshold"]:
            out.append(f"      (rule: {f['threshold']})")
        out.append("")
    if ck["experiments"]:
        out.append(f"WHAT-IF EXPERIMENTS ({ck['experiment_games']} paired games each, change vs your list, 95% interval)")
        out.append("-" * 40)
        for e in ck["experiments"]:
            out.append(f"{e['title']}: {e['description']}")
            for row in e["milestones"]:
                m = row.get("on_track")
                if m:
                    star = " *" if m["meaningful"] else ""
                    out.append(f"    {row['label']} by T{row['target_turn']}: {m['a']:.1f}% -> {m['b']:.1f}% ({m['diff']:+.1f} +/- {m['ci95']:.1f}){star}")
                else:
                    t = row["turn"]
                    out.append(f"    {row['label']}, average turn: {t['a']:.2f} -> {t['b']:.2f} ({t['diff']:+.2f} +/- {t['ci95']:.2f})")
            for m in e["deck"]:
                if m["meaningful"]:
                    k = m["digits"]
                    unit = "%" if m["unit"] == "%" else f" {m['unit']}"
                    out.append(f"    {m['metric']}: {m['a']:.{k}f}{unit} -> {m['b']:.{k}f}{unit}")
            out.append("")
        out.append("* meaningful: at least " + f"{MEANINGFUL_PP:g} points and outside the 95% interval")
        out.append("")
    if ck["skipped_experiments"]:
        out.append("Experiments not run: " + "; ".join(ck["skipped_experiments"]))
        out.append("")
    out.append(f"SPELLS THAT SIT IN HAND (drawn by T{ck['focus_turn']} but not cast by then; held interaction listed below)")
    out.append("-" * 40)
    live = [r for r in ck["stuck_cards"] if not r["held"]]
    for r in live[:10]:
        out.append(f"  {r['stuck_pct']:5.1f}% of games  {r['name']} [{r['role']}, mana value {r['mana_value']:g}]")
    if not live:
        out.append("  none")
    held = [r for r in ck["stuck_cards"] if r["held"]]
    if held:
        avg = sum(r["stuck_pct"] for r in held) / len(held)
        out.append(f"  held cards (never cast in a goldfish): {len(held)} cards, each in hand by T{ck['focus_turn']} in about {avg:.1f}% of games")
    out.append("")
    out.append(f"HAND BY ROLE ON T{ck['focus_turn']}")
    out.append("-" * 20)
    for r in ck["roles"]:
        if r["role"] in (roles.LAND,):
            label = "lands (unplayed)"
        else:
            label = r["label"]
        out.append(f"  {label:<28} {r['count']:>3} in deck, {r['avg_in_hand']:.2f} in hand on average, 2+ in {r['two_plus_in_hand_pct']:.1f}% of games")
    out.append("")
    for c in ck["caveats"]:
        out.append(f"Note: {c}")
    out.append("")
    out.append(report["credit"])
    return "\n".join(out)
