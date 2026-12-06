"""A single self-contained HTML file rendered from the JSON report.

No server and no external assets: inline CSS, inline SVG charts, a few lines
of JavaScript for hover tooltips. Every value shown on hover is also in a
table view under its chart."""

from __future__ import annotations

import html
import json
import math

from goldfish.report.static import text_read_line

W, H = 640, 220
ML, MR, MT, MB = 44, 16, 14, 30

CSS = """
.viz-root {
  color-scheme: light;
  --page: #f9f9f9; --surface-1: #ffffff; --text-primary: #191919; --text-secondary: #666666;
  --series-1: #257de0; --series-1-wash: rgba(37,125,224,0.10); --never: #9a9a9a;
  --grid: #e7e7e7; --axis: #c2c2c2; --border: rgba(11,11,11,0.10);
  --warn-bg: #fff6e0; --warn-ink: #5c4300; --critical: #dc3c3d;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
    --series-1: #338ced; --series-1-wash: rgba(51,140,237,0.12); --never: #6f6f6f;
    --grid: #303030; --axis: #474747; --border: rgba(255,255,255,0.10);
    --warn-bg: #2b2310; --warn-ink: #f3d58a;
  }
}
:root[data-theme="dark"] .viz-root {
  color-scheme: dark;
  --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
  --series-1: #338ced; --series-1-wash: rgba(51,140,237,0.12); --never: #6f6f6f;
  --grid: #303030; --axis: #474747; --border: rgba(255,255,255,0.10);
  --warn-bg: #2b2310; --warn-ink: #f3d58a;
}
* { box-sizing: border-box; }
body { margin: 0; }
.viz-root { background: var(--page); color: var(--text-primary);
  font: 14px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; padding: 28px 20px 60px; min-height: 100vh; }
main { max-width: 1060px; margin: 0 auto; }
h1 { font-size: 26px; font-weight: 600; margin: 0 0 4px; }
h2 { font-size: 17px; font-weight: 600; margin: 34px 0 10px; }
h3 { font-size: 14px; font-weight: 600; margin: 0 0 2px; }
.sub { color: var(--text-secondary); margin: 0 0 6px; }
.meta { color: var(--text-secondary); font-size: 13px; }
.meta b { color: var(--text-primary); font-weight: 600; }
.card { background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; }
.grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(440px, 1fr)); gap: 16px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
.tile .label { color: var(--text-secondary); font-size: 13px; }
.tile .value { font-size: 26px; font-weight: 600; margin-top: 2px; }
.tile .def { color: var(--text-secondary); font-size: 12px; margin-top: 4px; }
.warnings { background: var(--warn-bg); color: var(--warn-ink); border-radius: 10px; padding: 12px 16px; }
.warnings li { margin: 3px 0; }
.kind { font-weight: 600; text-transform: uppercase; font-size: 11px; letter-spacing: .04em; margin-right: 6px; }
svg { display: block; width: 100%; height: auto; overflow: visible; }
svg text { fill: var(--text-secondary); font: 11px system-ui, -apple-system, "Segoe UI", sans-serif; font-variant-numeric: tabular-nums; }
svg .val { fill: var(--text-primary); font-weight: 600; }
.gridline { stroke: var(--grid); stroke-width: 1; }
.baseline { stroke: var(--axis); stroke-width: 1; }
.bar { fill: var(--series-1); }
.bar.never { fill: var(--never); }
.hit { fill: transparent; cursor: default; }
.hit:hover + .bar, .hit:focus + .bar { opacity: .78; }
.line { fill: none; stroke: var(--series-1); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
.band { fill: var(--series-1-wash); }
.dot { fill: var(--series-1); stroke: var(--surface-1); stroke-width: 2; }
.cross { stroke: var(--axis); stroke-width: 1; visibility: hidden; }
details { margin-top: 8px; }
summary { color: var(--text-secondary); cursor: pointer; font-size: 12px; }
table { border-collapse: collapse; width: 100%; font-size: 12.5px; }
th, td { text-align: left; padding: 4px 8px; border-bottom: 1px solid var(--grid); vertical-align: top; }
th { color: var(--text-secondary); font-weight: 600; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
.tier { display: inline-block; min-width: 22px; text-align: center; border-radius: 4px; padding: 0 5px;
  border: 1px solid var(--border); font-weight: 600; }
.notes { color: var(--text-secondary); font-size: 12px; }
.policy { color: var(--text-secondary); font-size: 12.5px; margin: 2px 0; }
#tip { position: fixed; pointer-events: none; background: var(--surface-1); color: var(--text-primary);
  border: 1px solid var(--border); border-radius: 8px; padding: 6px 10px; font-size: 12px;
  box-shadow: 0 4px 14px rgba(0,0,0,.14); display: none; z-index: 10; max-width: 260px; }
#tip .v { font-weight: 600; font-size: 13px; }
#tip .l { color: var(--text-secondary); }
footer { margin-top: 40px; color: var(--text-secondary); font-size: 12px; }
"""

JS = """
(function () {
  const tip = document.getElementById('tip');
  function show(lines, x, y) {
    tip.replaceChildren();
    lines.forEach(function (ln, i) {
      const d = document.createElement('div');
      d.className = i === 0 ? 'v' : 'l';
      d.textContent = ln;
      tip.appendChild(d);
    });
    tip.style.display = 'block';
    const r = tip.getBoundingClientRect();
    tip.style.left = Math.min(window.innerWidth - r.width - 8, x + 14) + 'px';
    tip.style.top = Math.max(8, y - r.height - 10) + 'px';
  }
  function hide() { tip.style.display = 'none'; }
  document.querySelectorAll('[data-tip]').forEach(function (el) {
    const lines = JSON.parse(el.getAttribute('data-tip'));
    el.addEventListener('pointermove', function (e) { show(lines, e.clientX, e.clientY); });
    el.addEventListener('pointerleave', hide);
    el.addEventListener('focus', function () { const b = el.getBoundingClientRect(); show(lines, b.left + b.width / 2, b.top); });
    el.addEventListener('blur', hide);
  });
  document.querySelectorAll('[data-line]').forEach(function (ov) {
    const spec = JSON.parse(ov.getAttribute('data-line'));
    const svg = ov.ownerSVGElement;
    const cross = svg.querySelector('.cross');
    ov.addEventListener('pointermove', function (e) {
      const pt = svg.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY;
      const p = pt.matrixTransform(svg.getScreenCTM().inverse());
      let best = 0, bd = Infinity;
      spec.xs.forEach(function (x, i) { const d = Math.abs(x - p.x); if (d < bd) { bd = d; best = i; } });
      cross.setAttribute('x1', spec.xs[best]); cross.setAttribute('x2', spec.xs[best]);
      cross.style.visibility = 'visible';
      show(spec.tips[best], e.clientX, e.clientY);
    });
    ov.addEventListener('pointerleave', function () { cross.style.visibility = 'hidden'; hide(); });
  });
})();
"""


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def _nice_max(v: float) -> tuple[float, float]:
    """A clean axis maximum and tick step for values up to v."""
    if v <= 0:
        return 1.0, 0.25
    raw = v / 4
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        step = m * mag
        if step >= raw:
            break
    return step * math.ceil(v / step), step


def _fmt_tick(v: float) -> str:
    return f"{v:g}"


def _column_path(x, y, w, base):
    h = base - y
    r = min(4, h, w / 2)
    if h <= 0:
        return ""
    return (
        f"M{x:.1f},{base:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} "
        f"H{x + w - r:.1f} Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} V{base:.1f} Z"
    )


def _axes(ymax, step, unit_suffix=""):
    parts = []
    base = H - MB
    v = 0.0
    while v <= ymax + 1e-9:
        y = base - (v / ymax) * (H - MT - MB)
        cls = "baseline" if v == 0 else "gridline"
        parts.append(f'<line class="{cls}" x1="{ML}" x2="{W - MR}" y1="{y:.1f}" y2="{y:.1f}"/>')
        parts.append(f'<text x="{ML - 8}" y="{y + 4:.1f}" text-anchor="end">{_fmt_tick(v)}{unit_suffix}</text>')
        v += step
    return parts


def column_chart(labels, values, tips, *, unit_suffix="", never_index=None, label_values=None, ymax=None, aria=""):
    """Single series columns. `tips[i]` is a list of tooltip lines. `label_values`
    marks which columns get a direct value label (selective, never all)."""
    vmax = max(values) if values else 0
    top, step = _nice_max(ymax if ymax is not None else vmax)
    n = len(values)
    band = (W - ML - MR) / max(n, 1)
    bw = min(24, band * 0.62)
    base = H - MB
    parts = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}">']
    parts += _axes(top, step, unit_suffix)
    for i, (lab, v) in enumerate(zip(labels, values)):
        cx = ML + band * i + band / 2
        x = cx - bw / 2
        y = base - (v / top) * (H - MT - MB) if top else base
        cls = "bar never" if never_index is not None and i == never_index else "bar"
        tip = esc(json.dumps(tips[i]))
        parts.append(
            f'<rect class="hit" x="{ML + band * i:.1f}" y="{MT}" width="{band:.1f}" height="{H - MT - MB}" '
            f'tabindex="0" data-tip="{tip}" aria-label="{esc(" ".join(tips[i]))}"/>'
        )
        path = _column_path(x, y, bw, base)
        if path:
            parts.append(f'<path class="{cls}" d="{path}" pointer-events="none"/>')
        parts.append(f'<text x="{cx:.1f}" y="{base + 16}" text-anchor="middle">{esc(lab)}</text>')
        if label_values and i in label_values and v > 0:
            parts.append(f'<text class="val" x="{cx:.1f}" y="{y - 6:.1f}" text-anchor="middle">{esc(label_values[i])}</text>')
    parts.append("</svg>")
    return "".join(parts)


def line_band_chart(xs_labels, mean, lo, hi, *, aria=""):
    vmax = max(hi + mean) if mean else 1
    top, step = _nice_max(vmax)
    n = len(mean)
    base = H - MB
    span = (W - ML - MR - 20)

    def X(i):
        return ML + 10 + (span * i / max(n - 1, 1))

    def Y(v):
        return base - (v / top) * (H - MT - MB)

    parts = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}">']
    parts += _axes(top, step)
    band_pts = [f"{X(i):.1f},{Y(hi[i]):.1f}" for i in range(n)] + [f"{X(i):.1f},{Y(lo[i]):.1f}" for i in reversed(range(n))]
    parts.append(f'<polygon class="band" points="{" ".join(band_pts)}"/>')
    parts.append(f'<polyline class="line" points="{" ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(mean))}"/>')
    parts.append(f'<circle class="dot" cx="{X(n - 1):.1f}" cy="{Y(mean[-1]):.1f}" r="4"/>')
    parts.append(f'<text class="val" x="{X(n - 1) - 8:.1f}" y="{Y(mean[-1]) - 10:.1f}" text-anchor="end">{mean[-1]:.1f}</text>')
    for i, lab in enumerate(xs_labels):
        parts.append(f'<text x="{X(i):.1f}" y="{base + 16}" text-anchor="middle">{esc(lab)}</text>')
    parts.append(f'<line class="cross" x1="0" x2="0" y1="{MT}" y2="{base}"/>')
    spec = {
        "xs": [round(X(i), 1) for i in range(n)],
        "tips": [[f"{mean[i]:.2f} mana on average", f"turn {i + 1}", f"middle half {lo[i]:g} to {hi[i]:g}"] for i in range(n)],
    }
    parts.append(
        f'<rect class="hit" x="{ML}" y="{MT}" width="{W - ML - MR}" height="{H - MT - MB}" data-line="{esc(json.dumps(spec))}"/>'
    )
    parts.append("</svg>")
    return "".join(parts)


def table(headers, rows, num_cols=()):
    out = ["<table><thead><tr>"]
    for i, h in enumerate(headers):
        out.append(f'<th class="{"num" if i in num_cols else ""}">{esc(h)}</th>')
    out.append("</tr></thead><tbody>")
    for r in rows:
        out.append("<tr>" + "".join(f'<td class="{"num" if i in num_cols else ""}">{esc(c)}</td>' for i, c in enumerate(r)) + "</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def _details(inner: str, label="Table view") -> str:
    return f"<details><summary>{esc(label)}</summary>{inner}</details>"


def _turn(v):
    return "never" if v is None else f"turn {v}"


def _pct(v: float) -> str:
    """Whole percent, except small values, which must not round to a misleading 0%."""
    return f"{v:.1f}%" if 0 < v < 9.95 else f"{v:.0f}%"


def _sentence(s: str) -> str:
    return s[:1].upper() + s[1:]


def render_html(report: dict) -> str:
    """The whole report as one self-contained HTML file."""
    settings = report.get("settings")
    sim = report.get("sim")
    sections = [_header(report), _warnings(report)]
    if sim:
        sections += [_at_a_glance(sim), _milestones(sim, settings["horizon_turns"]), _by_turn(sim, settings["horizon_turns"])]
    sections += [_static(report["static"]), _fidelity(report)]
    if settings:
        sections.append(_assumptions(settings, sim))
    sections.append(f"<footer>{esc(report['credit'])} Generated by mtg-goldfish {esc(report['tool']['version'])} at {esc(report['generated_at'])}.</footer>")
    title = f"Goldfish report: {report['deck']['name']}"
    return (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{esc(title)}</title><style>{CSS}</style></head>"
        f"<body><div class='viz-root'><main>{''.join(sections)}</main><div id='tip' role='tooltip'></div></div>"
        f"<script>{JS}</script></body></html>"
    )


def _header(report: dict) -> str:
    d, s = report["deck"], report.get("settings")
    cmd = ", ".join(d["commanders"]) or "no commander identified"
    out = f"<h1>{esc(d['name'])}</h1>"
    out += f'<p class="sub">{esc(cmd)} · identity {esc(d["identity"])} · library {d["library_size"]} cards</p>'
    if s:
        mode = "multiplayer: nobody skips the first draw, first mulligan free" if s["game"] == "multiplayer" else (
            "two player, " + ("on the play" if s["skip_first_draw"] else "on the draw")
        )
        out += f'<p class="meta">Seed <b>{s["seed"]}</b> · <b>{s["iterations"]:,}</b> games · horizon <b>{s["horizon_turns"]}</b> turns · {esc(mode)}</p>'
    return out


def _warnings(report: dict) -> str:
    if not report["warnings"]:
        return ""
    items = "".join(f'<li><span class="kind">{esc(w["kind"])}</span>{esc(w["message"])}</li>' for w in report["warnings"])
    return f'<h2>Warnings ({len(report["warnings"])})</h2><div class="warnings"><ul style="margin:0;padding-left:18px">{items}</ul></div>'


def _at_a_glance(sim: dict) -> str:
    tiles = [
        ("Colour screw, any turn", f"{sim['colour_screw_any_pct']}%", sim["definitions"]["colour_screw"]),
        ("Screw", f"{sim['screw_pct']}%", sim["definitions"]["screw"]),
        ("Flood", f"{sim['flood_pct']}%", sim["definitions"]["flood"]),
    ]
    first_key = next(iter(sim["mulligans_pct"]))
    tiles.append(("Kept the first 7", f"{sim['mulligans_pct'][first_key]}%", ", ".join(f"{k} {v}%" for k, v in sim["mulligans_pct"].items())))
    cards = "".join(
        f'<div class="card tile"><div class="label">{esc(label)}</div><div class="value">{esc(value)}</div><div class="def">{esc(_sentence(definition))}</div></div>'
        for label, value, definition in tiles
    )
    return f"<h2>At a glance</h2><div class='tiles'>{cards}</div>"


def _milestones(sim: dict, horizon: int) -> str:
    return "<h2>Milestones</h2><div class='grid2'>" + "".join(_milestone_card(m, sim["games"], horizon) for m in sim["milestones"]) + "</div>"


def _milestone_card(m: dict, games: int, horizon: int) -> str:
    labels = [f"T{t}" for t in range(1, horizon + 1)] + ["never"]
    counts = m["histogram"] + [m["never"]]
    pct = [100 * c / games for c in counts]
    tips = [[f"{pct[i]:.1f}% of games", f"reached on turn {i + 1}", f"by turn {i + 1}: {m['by_turn_pct'][i]}%"] for i in range(horizon)]
    tips.append([f"{m['never_pct']}% of games", f"never within {horizon} turns"])
    label_values = {}
    if any(counts[:horizon]):
        most = max(range(horizon), key=lambda i: counts[i])
        label_values[most] = _pct(pct[most])
    if m["never"]:
        label_values[horizon] = _pct(m["never_pct"])
    chart = column_chart(labels, pct, tips, unit_suffix="%", never_index=horizon, label_values=label_values,
                         aria=f"{m['label']}: share of games by turn reached")
    rows = [[labels[i], f"{pct[i]:.2f}%", f"{m['by_turn_pct'][i]}%" if i < horizon else ""] for i in range(horizon + 1)]
    return (
        f'<div class="card"><h3>{esc(m["label"])}</h3>'
        f'<p class="sub">Median {_turn(m["median"])}, middle half {_turn(m["p25"])} to {_turn(m["p75"])}. '
        f'Never within {horizon} turns: <b>{m["never_pct"]}%</b>.</p>{chart}'
        f'{_details(table(["Turn", "Reached that turn", "Reached by then"], rows, (1, 2)))}'
        f'<p class="notes">{esc(m["description"])}</p></div>'
    )


def _by_turn(sim: dict, horizon: int) -> str:
    turns = [f"T{t}" for t in range(1, horizon + 1)]
    return ("<h2>By turn</h2><div class='grid2'>" + _mana_card(sim, turns) + _land_drop_card(sim, turns)
            + _colour_screw_card(sim, turns) + _kill_clock_card(sim["kill_clock"], turns) + "</div>")


def _kill_clock_card(kc: dict, turns: list[str]) -> str:
    out_by = kc["all_out_by_turn_pct"]
    chart = column_chart(
        turns, out_by, [[f"{v}%", f"every opponent out by turn {i + 1}"] for i, v in enumerate(out_by)],
        unit_suffix="%", ymax=100, label_values={len(turns) - 1: f"{out_by[-1]:.0f}%"}, aria="Every opponent out, by turn",
    )
    who = f"{kc['opponents']} opponent{'s' if kc['opponents'] > 1 else ''} at {kc['starting_life']} life"
    how = ", ".join(f"{k} {v}%" for k, v in kc["how"].items()) or "no game got there"
    rows = [[turns[i], f"{out_by[i]}%", f"{kc['first_out_by_turn_pct'][i]}%", f"{kc['life_lost_by_turn'][i]:.0f}"]
            for i in range(len(turns))]
    return (
        f'<div class="card"><h3>Kill clock</h3><p class="sub">Share of games with every opponent out by each turn ({esc(who)}). '
        f'Median {_turn(kc["median"])}; not within the horizon: <b>{kc["never_pct"]}%</b>. Last opponent out by: {esc(how)}.</p>{chart}'
        f'{_details(table(["Turn", "All out by then", "One out by then", "Life lost, all opponents"], rows, (1, 2, 3)))}'
        f'<p class="notes">{esc(_sentence(kc["definition"]))}</p></div>'
    )


def _mana_card(sim: dict, turns: list[str]) -> str:
    mana = sim["mana_by_turn"]
    chart = line_band_chart(turns, mana, sim["mana_p25_by_turn"], sim["mana_p75_by_turn"], aria="Average mana available by turn")
    rows = [[turns[i], f"{mana[i]:.2f}", f"{sim['mana_p25_by_turn'][i]:g} to {sim['mana_p75_by_turn'][i]:g}",
             f"{sim['lands_by_turn'][i]:.2f}", f"{sim['mana_spent_by_turn'][i]:.2f}"] for i in range(len(turns))]
    return (
        f'<div class="card"><h3>Mana available</h3><p class="sub">Average, with the middle half of games shaded. {esc(_sentence(sim["definitions"]["mana_available"]))}.</p>{chart}'
        f'{_details(table(["Turn", "Average", "Middle half", "Lands in play", "Mana spent"], rows, (1, 3, 4)))}</div>'
    )


def _land_drop_card(sim: dict, turns: list[str]) -> str:
    drops = sim["land_drop_pct_by_turn"]
    chart = column_chart(
        turns, drops, [[f"{v}%", f"made a land drop on turn {i + 1}"] for i, v in enumerate(drops)],
        unit_suffix="%", ymax=100, label_values={0: f"{drops[0]:.0f}%", len(turns) - 1: f"{drops[-1]:.0f}%"}, aria="Land drop rate by turn",
    )
    return (
        f'<div class="card"><h3>Land drop rate</h3><p class="sub">Share of games that played a land that turn.</p>{chart}'
        f'{_details(table(["Turn", "Land drop"], [[turns[i], f"{v}%"] for i, v in enumerate(drops)], (1,)))}</div>'
    )


def _colour_screw_card(sim: dict, turns: list[str]) -> str:
    screw = sim["colour_screw_pct_by_turn"]
    peak = max(range(len(turns)), key=lambda i: screw[i])
    chart = column_chart(
        turns, screw, [[f"{v}%", f"colour screwed on turn {i + 1}"] for i, v in enumerate(screw)],
        unit_suffix="%", label_values={peak: f"{screw[peak]:.0f}%"}, aria="Colour screw by turn",
    )
    return (
        f'<div class="card"><h3>Colour screw by turn</h3><p class="sub">{esc(_sentence(sim["definitions"]["colour_screw"]))}.</p>{chart}'
        f'{_details(table(["Turn", "Colour screwed"], [[turns[i], f"{v}%"] for i, v in enumerate(screw)], (1,)))}</div>'
    )


def _static(st: dict) -> str:
    return "<h2>Deck, before any simulation</h2><div class='grid2'>" + _curve_card(st) + _colour_card(st) + "</div>"


def _curve_card(st: dict) -> str:
    curve = st["curve"]
    keys = list(curve)
    vals = [curve[k] for k in keys]
    peak = max(range(len(vals)), key=lambda i: vals[i])
    chart = column_chart(keys, vals, [[f"{v} cards", f"mana value {k}"] for k, v in zip(keys, vals)], label_values={peak: str(vals[peak])}, aria="Mana curve")
    return (
        f'<div class="card"><h3>Mana curve</h3><p class="sub">{st["nonland"]} nonland cards, average mana value {st["average_mana_value"]}; '
        f'{st["lands"]} lands and {st["mdfc_lands"]} modal double faced lands.</p>{chart}'
        f'{_details(table(["Mana value", "Cards"], [[k, v] for k, v in curve.items()], (1,)))}</div>'
    )


def _colour_card(st: dict) -> str:
    rows = [[c, f"{st['pips'][c]:g}", st["sources"][c], st["land_sources"][c]] for c in "WUBRGC" if st["pips"][c] or st["sources"][c]]
    types = ", ".join(f"{k} {v}" for k, v in st["types"].items() if v)
    roles = ", ".join(f"{k} {v}" for k, v in st["roles"].items())
    return (
        f'<div class="card"><h3>Colour demand and sources</h3><p class="sub">Pips in costs against cards that can make each colour.</p>'
        f'{table(["Colour", "Pips", "Sources", "of which lands"], rows, (1, 2, 3))}'
        f'<p class="notes" style="margin-top:10px"><b>Types:</b> {esc(types)}<br><b>Roles:</b> {esc(roles)}</p>'
        + "".join(f'<p class="notes">{esc(n)}</p>' for n in st["notes"])
        + "</div>"
    )


def _fidelity(report: dict) -> str:
    tiers = report["static"]["tiers"]
    summary = ", ".join(f"Tier {k}: {v}" for k, v in tiers.items() if k != "0") + (f", unmatched: {tiers['0']}" if "0" in tiers else "")
    rows = []
    for r in sorted(report["cards"], key=lambda r: (r["tier"], r["role"], r["name"])):
        tier = "?" if r["tier"] == 0 else str(r["tier"])
        name = esc(r["name"]) + (" <span class='notes'>(commander)</span>" if r["commander"] else "")
        notes = "".join(f"<div>{esc(n)}</div>" for n in r["notes"])
        rows.append(
            f"<tr><td><span class='tier'>{tier}</span></td><td>{name}</td><td class='num'>{r['qty']}</td>"
            f"<td>{esc(r['role'])}</td><td>{esc(r['behaviour'])}<div class='notes'>{notes}</div></td></tr>"
        )
    tr = report["static"]["text_read"]
    unread = "".join(f"<p class='notes'><b>{label}:</b> {esc(', '.join(names))}</p>"
                     for label, names in (("Text not read", tr["none_names"]), ("Text read in part", tr["partial_names"])) if names)
    return (
        f"<h2>Card fidelity</h2><p class='sub'>{esc(summary)} (counting copies). Tier 1 cards are cast as a generic N-drop with their text "
        "ignored; a Tier 1 creature still attacks with its printed power and keywords.</p>"
        f"<p>{esc(text_read_line(tr))}</p>{unread}"
        "<div class='card'><table><thead><tr><th>Tier</th><th>Card</th><th class='num'>Qty</th><th>Role</th><th>Behaviour and notes</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>"
    )


def _assumptions(settings: dict, sim: dict | None) -> str:
    out = "<h2>Assumptions</h2><div class='card'>"
    for label, key in (("Mulligan", "mulligan_policy"), ("Lands", "land_policy"), ("Casting", "cast_policy"),
                       ("Combat", "combat_policy"), ("Commander tax", "commander_tax")):
        out += f"<p class='policy'><b>{label}.</b> {esc(settings[key])}</p>"
    if sim:
        for k, v in sim["definitions"].items():
            out += f"<p class='policy'><b>{esc(k.replace('_', ' ').capitalize())}.</b> {esc(v)}</p>"
    return out + "</div>"
