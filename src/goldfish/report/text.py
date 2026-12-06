"""The simulation report as plain text."""

from __future__ import annotations

from goldfish.report.static import text_read_line


def _turn_label(v) -> str:
    return "never" if v is None else f"T{v}"


def _bar(frac: float, width: int = 30) -> str:
    full = int(round(frac * width))
    return "#" * full + "." * (width - full)


def render_static(report: dict) -> list[str]:
    st = report["static"]
    out = ["STATIC", "------"]
    out.append(
        f"{st['total_cards']} cards: {st['lands']} lands, {st['mdfc_lands']} modal double faced lands, "
        f"{st['nonland']} nonland (average mana value {st['average_mana_value']})"
    )
    curve = st["curve"]
    peak = max(curve.values()) or 1
    out.append("Curve (nonland, including commanders):")
    for k, v in curve.items():
        out.append(f"  {k:>2} | {_bar(v / peak, 24)} {v}")
    out.append("Colour      " + "".join(f"{c:>7}" for c in "WUBRGC"))
    out.append("Pips        " + "".join(f"{st['pips'][c]:>7.1f}" for c in "WUBRGC"))
    out.append("Sources     " + "".join(f"{st['sources'][c]:>7}" for c in "WUBRGC"))
    out.append("  of which lands" + "".join(f"{st['land_sources'][c]:>7}" for c in "WUBRGC")[4:])
    out.append("Types: " + ", ".join(f"{k} {v}" for k, v in st["types"].items() if v))
    out.append("Roles: " + ", ".join(f"{k} {v}" for k, v in st["roles"].items()))
    for note in st["notes"]:
        out.append(f"  ({note})")
    return out


def render_cards(report: dict) -> list[str]:
    out = ["CARD FIDELITY", "-------------"]
    tiers = report["static"]["tiers"]
    out.append(
        "Tier counts (cards): "
        + ", ".join(f"Tier {k}: {v}" for k, v in tiers.items() if k != "0")
        + (f", UNMATCHED: {tiers['0']}" if "0" in tiers else "")
    )
    tr = report["static"]["text_read"]
    out.append(text_read_line(tr))
    if tr["none_names"]:
        out.append("  Text not read: " + ", ".join(tr["none_names"]))
    if tr["partial_names"]:
        out.append("  Text read in part: " + ", ".join(tr["partial_names"]))
    labels = {
        0: "UNMATCHED (placeholder in the library, never cast)",
        3: "Tier 3: scripted",
        2: "Tier 2: role and effects from card data",
        1: "Tier 1: text ignored, cast as a generic N-drop",
    }
    for tier in (0, 3, 2, 1):
        rows = [r for r in report["cards"] if r["tier"] == tier]
        if not rows:
            continue
        out.append("")
        out.append(labels[tier])
        for r in sorted(rows, key=lambda r: (r["role"], r["name"])):
            mark = " [commander]" if r["commander"] else ""
            qty = f"{r['qty']}x " if r["qty"] > 1 else ""
            out.append(f"  {qty}{r['name']}{mark}  ({r['role']})")
            if tier != 1 or not r["behaviour"].endswith(": card text ignored"):
                out.append(f"      {r['behaviour']}")
            for n in r["notes"]:
                out.append(f"      note: {n}")
    return out


def render_kill_clock(kc: dict, horizon: int) -> list[str]:
    who = f"{kc['opponents']} opponent{'s' if kc['opponents'] > 1 else ''} at {kc['starting_life']} life"
    out = [f"KILL CLOCK ({who})", "----------"]
    out.append(f"Every opponent out: median {_turn_label(kc['median'])}, middle half {_turn_label(kc['p25'])} to "
               f"{_turn_label(kc['p75'])}, not within {horizon} turns: {kc['never_pct']}%")
    out.append("Turn            " + "".join(f"{t:>6}" for t in range(1, horizon + 1)))
    out.append("All out by %    " + "".join(f"{x:>6.1f}" for x in kc["all_out_by_turn_pct"]))
    out.append("One out by %    " + "".join(f"{x:>6.1f}" for x in kc["first_out_by_turn_pct"]))
    out.append("Life lost (all) " + "".join(f"{x:>6.0f}" for x in kc["life_lost_by_turn"]))
    if kc["how"]:
        out.append("Last opponent out by: " + ", ".join(f"{k} {v}%" for k, v in kc["how"].items()))
    out.append(f"Kill clock means: {kc['definition']}")
    out.append("")
    return out


def render_text(report: dict, show_cards: bool = True) -> str:
    out: list[str] = []
    d = report["deck"]
    out.append(f"Goldfish report: {d['name']}")
    out.append("=" * len(out[0]))
    cmd = ", ".join(d["commanders"]) or "none identified"
    out.append(f"Commander: {cmd} | identity {d['identity']} | library {d['library_size']} cards")
    s = report.get("settings")
    if s:
        mode = "multiplayer (nobody skips the first draw, first mulligan free)" if s["game"] == "multiplayer" else (
            "two player, " + ("on the play (skip first draw)" if s["skip_first_draw"] else "on the draw")
        )
        out.append(f"Seed {s['seed']} | {s['iterations']} games | horizon {s['horizon_turns']} turns | {mode}")
        out.append(f"Mulligan: {s['mulligan_policy']}")
        out.append(f"Lands: {s['land_policy']}")
        out.append(f"Casting: {s['cast_policy']}")
        out.append(f"Combat: {s['combat_policy']}")
        out.append(f"Commander tax: {s['commander_tax']}")
    out.append("")

    warns = report["warnings"]
    if warns:
        out.append(f"WARNINGS ({len(warns)})")
        out.append("--------")
        for w in warns:
            out.append(f"  [{w['kind']}] {w['message']}")
        out.append("")

    sim = report.get("sim")
    if sim:
        H = s["horizon_turns"]
        out.append("MILESTONES" + (" (defaults: no milestones in config)" if s["milestones_are_default"] else ""))
        out.append("----------")
        for m in sim["milestones"]:
            out.append(f"{m['label']}  [{m['description']}]")
            out.append(
                f"  median {_turn_label(m['median'])}, middle half {_turn_label(m['p25'])} to {_turn_label(m['p75'])}, "
                f"never within {H} turns: {m['never_pct']}%"
            )
            peak = max(m["histogram"] + [m["never"]]) or 1
            games = sim["games"]
            for t, c in enumerate(m["histogram"], start=1):
                if c:
                    out.append(f"  T{t:<3}{_bar(c / peak)} {100 * c / games:5.1f}%  (by T{t}: {m['by_turn_pct'][t - 1]}%)")
            if m["never"]:
                out.append(f"  never {_bar(m['never'] / peak)} {m['never_pct']:5.1f}%")
            out.append("")

        out.append("BY TURN")
        out.append("-------")
        out.append("Turn            " + "".join(f"{t:>6}" for t in range(1, H + 1)))
        out.append("Mana available  " + "".join(f"{x:>6.2f}" for x in sim["mana_by_turn"]))
        out.append("Lands in play   " + "".join(f"{x:>6.2f}" for x in sim["lands_by_turn"]))
        out.append("Land drop %     " + "".join(f"{x:>6.1f}" for x in sim["land_drop_pct_by_turn"]))
        out.append("Mana spent      " + "".join(f"{x:>6.2f}" for x in sim["mana_spent_by_turn"]))
        out.append("Colour screw %  " + "".join(f"{x:>6.1f}" for x in sim["colour_screw_pct_by_turn"]))
        out.append("")
        out.extend(render_kill_clock(sim["kill_clock"], H))
        out.append("DECK")
        out.append("----")
        out.append("Mulligans: " + ", ".join(f"{k} {v}%" for k, v in sim["mulligans_pct"].items()))
        defs = sim["definitions"]
        out.append(f"Flood {sim['flood_pct']}%  ({defs['flood']})")
        out.append(f"Screw {sim['screw_pct']}%  ({defs['screw']})")
        out.append(f"Colour screw on any turn: {sim['colour_screw_any_pct']}%  ({defs['colour_screw']})")
        out.append(f"Mana available means: {defs['mana_available']}")
        out.append("")

    out.extend(render_static(report))
    out.append("")
    if show_cards:
        out.extend(render_cards(report))
        out.append("")
    out.append(report["credit"])
    return "\n".join(out)
