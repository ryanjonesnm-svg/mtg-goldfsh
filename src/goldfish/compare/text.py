"""The comparison as plain text."""

from __future__ import annotations


def _fmt(m: dict) -> str:
    sig = " *" if m["significant"] else ""
    k = m["digits"]
    return f"{m['a']:>8.{k}f} {m['b']:>8.{k}f}   {m['diff']:+.{k}f} ± {m['ci95']:.{k}f} {m['unit']}{sig}"


def render_compare_text(cmp: dict, name_a: str, name_b: str, diff: dict, settings_line: str) -> str:
    out = [f"Comparison: A = {name_a}, B = {name_b}", "=" * 40, settings_line]
    if cmp["paired"]:
        out.append(
            "Paired: both decks shuffled identically in every game (same seed, aligned slots). "
            "Confidence intervals are on per-game differences."
        )
    else:
        out.append(
            "NOT paired: the libraries differ in size, so shuffles cannot be aligned. "
            "Intervals assume independent runs and are wider."
        )
    out.append("")
    out.append(f"Only in A: {', '.join(f'{n}x {k}' if n > 1 else k for k, n in diff['only_in_a']) or 'nothing'}")
    out.append(f"Only in B: {', '.join(f'{n}x {k}' if n > 1 else k for k, n in diff['only_in_b']) or 'nothing'}")
    if diff["commanders_a"] != diff["commanders_b"]:
        out.append(f"Commanders differ: A {diff['commanders_a']} vs B {diff['commanders_b']}")
    out.append("")
    out.append(f"{'':44}{'A':>8} {'B':>8}   B - A (95% interval)")
    for m in cmp["milestones"]:
        out.append(m["label"])
        for key in ("reached", "turn"):
            row = m[key]
            out.append(f"  {row['metric']:<42}{_fmt(row)}")
        if "per_game" in m:
            pg = m["per_game"]
            out.append(f"  per game: B earlier {pg['b_earlier_pct']}%, same {pg['same_pct']}%, later {pg['b_later_pct']}%")
    out.append("Deck")
    for row in cmp["deck"]:
        out.append(f"  {row['metric']:<42}{_fmt(row)}")
    out.append("")
    out.append("* the interval excludes zero: the difference is unlikely to be noise at this iteration count.")
    return "\n".join(out)
