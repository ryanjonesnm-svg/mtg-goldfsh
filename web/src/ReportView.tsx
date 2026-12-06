import { useMemo, useState } from "react";
import { CumulativeChart, StackedColumns, SweepChart, type SweepPoint } from "./charts";
import { AdviceView } from "./AdviceView";
import type { BracketEstimate, ComboRow, ExperimentRow, Finding, MilestoneStatus, Report } from "./types";
import { Badge, ChartOrTable, ROLE_LABEL, TrackBadge, pct, signed } from "./ui";

// Fixed entity to colour mapping (categorical slots 1 to 4, in validated order).
const STALL_COLOURS: Record<string, string> = {
  "no spells in hand": "var(--series-1)",
  "only held cards (interaction, rituals, uncastable)": "var(--series-2)",
  "missing a colour": "var(--series-3)",
  "everything cost more than the mana available": "var(--series-4)",
};

const AREA_LABEL: Record<string, string> = {
  strategy: "Strategy", lands: "Lands", colours: "Colours", bricks: "Stalled turns", interaction: "Interaction",
  tutors: "Tutors", cards: "Card flow", fidelity: "Card modelling",
};

/** " (target)" beside the target turn in a milestone's table; with a range, its first and last turns are marked. */
function targetNote(m: MilestoneStatus, turn: number): string {
  if (turn === m.target_turn) return m.target_from ? " (end of target)" : " (target)";
  if (turn === m.target_from) return " (start of target)";
  return m.target_from && m.target_turn && turn > m.target_from && turn < m.target_turn ? " (in target)" : "";
}

function MilestoneCard({ m, bar }: { m: MilestoneStatus; bar: number }) {
  return (
    <div className="ms-card">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <strong>{m.label}</strong>
        <TrackBadge onTrack={m.on_track} />
      </div>
      <div className="sub">{m.description}</div>
      <div className="row" style={{ alignItems: "baseline", margin: "0.4rem 0" }}>
        {m.target_turn ? (
          <>
            <span className="hero">{pct(m.by_target_pct)}</span>
            <span className="sub">
              of games by turn {m.target_turn}{m.target_from ? `, the end of your ${m.target_text} target` : ""} (needs {bar}%)
              {m.target_from ? `; ${pct(m.by_from_pct)} by turn ${m.target_from}` : ""}
            </span>
          </>
        ) : (
          <span className="sub">No target turn set.</span>
        )}
      </div>
      <div className="sub">
        {m.turn_at_bar ? `${bar}% of games get there by turn ${m.turn_at_bar}.` : `Fewer than ${bar}% of games get there within the horizon.`}
        {m.never_pct > 0 ? ` Never reached in ${pct(m.never_pct)} of games.` : ""}
      </div>
      <ChartOrTable
        title=""
        chart={<CumulativeChart byTurn={m.by_turn_pct} bar={bar} target={m.target_turn} targetFrom={m.target_from} label={m.label} />}
        table={
          <table>
            <thead><tr><th>Turn</th><th className="num">Reached by then</th></tr></thead>
            <tbody>{m.by_turn_pct.map((p, i) => <tr key={i}><td>T{i + 1}{targetNote(m, i + 1)}</td><td className="num">{pct(p)}</td></tr>)}</tbody>
          </table>
        }
      />
    </div>
  );
}

function winsCounted(milestones: string[], killClock: boolean): string {
  const parts = [...milestones];
  if (killClock) parts.push("the kill clock (every opponent out)");
  return parts.length ? parts.join(", ") : "none";
}

function comboKind(c: ComboRow): string {
  const parts: string[] = [];
  if (c.infinite) parts.push("Infinite");
  if (c.win === "all") parts.push("wins the game");
  else if (c.win === "one") parts.push("one opponent loses");
  if (c.mass_land_denial.length) parts.push("mass land denial");
  if (!parts.length) return "Not infinite, not a win on its own";
  const text = parts.join(", ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function ComboNotes({ c }: { c: ComboRow }) {
  if (!c.simulated) {
    return <>Not simulated: only infinite combos and combos that win on their own are, up to a limit.{c.mana_needed ? ` Needs ${c.mana_needed}.` : ""}</>;
  }
  const checked = c.checked ?? [];
  const assumed = c.assumed ?? [];
  const unmodelled = c.unmodelled ?? [];
  const count = checked.length + assumed.length + unmodelled.length;
  return (
    <>
      {c.ready_pct !== undefined && `Ready in ${pct(c.ready_pct)} of games within ${c.horizon_turns} turns${c.median_ready_turn ? `, half by T${c.median_ready_turn}` : ""}. `}
      {c.held_in_hand && c.held_in_hand.length > 0 ? `${c.held_in_hand.join(" and ")} held in hand for it. ` : ""}
      {c.mana_needed ? `Needs ${c.mana_needed}. ` : ""}
      {count > 0 && (
        <details>
          <summary>
            Conditions: {checked.length} checked{assumed.length ? `, ${assumed.length} true in any goldfish` : ""}
            {unmodelled.length ? `, ${unmodelled.length} assumed met` : ""}
          </summary>
          <ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem" }}>
            {checked.map((t) => <li key={`c-${t}`}>Checked: {t}</li>)}
            {assumed.map((t) => <li key={`a-${t}`}>True in a goldfish: {t}</li>)}
            {unmodelled.map((t) => <li key={`u-${t}`}>Not simulated, assumed met: {t}</li>)}
          </ul>
        </details>
      )}
    </>
  );
}

function EarlyCombos({ early }: { early: BracketEstimate["early_combos"] }) {
  return (
    <div>
      <h3 style={{ margin: "0.8rem 0 0.3rem" }}>Infinite combos early in the game</h3>
      <p className="muted" style={{ margin: 0 }}>
        Bracket 3 allows no two-card infinite combos early in the game. The tool counts a combo as early when it is ready by
        turn {early.turn} in {early.too_fast_pct}% of games or more. Ready by turn {early.turn}: {pct(early.pct)} of games
        {early.too_early ? ", so this deck counts as bracket 4." : "."}
      </p>
      {early.combos.length > 0 && (
        <ul className="muted" style={{ margin: "0.3rem 0 0" }}>
          {early.combos.map((c) => <li key={c.label}>{c.label}: {pct(c.pct)} by turn {early.turn}</li>)}
        </ul>
      )}
    </div>
  );
}

function KillClockPanel({ report }: { report: Report }) {
  const kc = report.sim?.kill_clock;
  if (!kc) return null;
  const H = kc.all_out_by_turn_pct.length;
  const killedPct = 100 - kc.never_pct;
  const how = Object.entries(kc.how).sort((a, b) => b[1] - a[1]);
  const who = kc.opponents === 1 ? "the opponent" : `all ${kc.opponents} opponents`;
  return (
    <section className="panel stack">
      <h2 style={{ margin: 0 }}>Kill clock</h2>
      <div className="row" style={{ alignItems: "baseline" }}>
        {kc.median ? (
          <>
            <span className="hero">T{kc.median}</span>
            <span className="sub">
              half of games have {who} out by then{kc.p25 && kc.p75 ? ` (a quarter by T${kc.p25}, three quarters by T${kc.p75})` : ""}.
            </span>
          </>
        ) : (
          <>
            <span className="hero">{pct(killedPct)}</span>
            <span className="sub">of games have {who} out within {H} turns.</span>
          </>
        )}
      </div>
      <p className="muted" style={{ margin: 0 }}>
        {kc.opponents > 1 && `The first opponent is out by T${H} in ${pct(kc.first_out_by_turn_pct[H - 1])} of games. `}
        By T{H} the {kc.opponents === 1 ? "opponent has" : "opponents have"} lost {kc.life_lost_by_turn[H - 1].toFixed(1)} of
        {" "}{kc.opponents * kc.starting_life} life{kc.opponents > 1 ? " between them" : ""}, on average.
        {how.length > 0 && ` How the last opponent went out: ${how.map(([k, v]) => `${k} ${pct(v)}`).join(", ")}.`}
      </p>
      <ChartOrTable
        title={`Every opponent out, by turn`}
        chart={<CumulativeChart byTurn={kc.all_out_by_turn_pct} bar={null} target={null} label="Every opponent out" />}
        table={
          <table>
            <thead>
              <tr>
                <th>Turn</th><th className="num">Every opponent out</th>
                {kc.opponents > 1 && <th className="num">First opponent out</th>}
                <th className="num">Life lost{kc.opponents > 1 ? ", all opponents" : ""}</th>
              </tr>
            </thead>
            <tbody>
              {kc.all_out_by_turn_pct.map((p, i) => (
                <tr key={i}>
                  <td>T{i + 1}</td>
                  <td className="num">{pct(p)}</td>
                  {kc.opponents > 1 && <td className="num">{pct(kc.first_out_by_turn_pct[i])}</td>}
                  <td className="num">{kc.life_lost_by_turn[i].toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        }
      />
      <p className="muted" style={{ margin: 0 }}>Out means {kc.definition}</p>
      {report.sim?.board_limit && report.sim.board_limit.games > 0 && (
        <p className="muted" style={{ margin: 0 }}>
          {report.sim.board_limit.games === 1 ? "1 game" : `${report.sim.board_limit.games} games`} reached{" "}
          {report.sim.board_limit.limit} permanents on the battlefield, the most a game keeps. No more tokens were made
          {report.sim.board_limit.games === 1 ? " in it" : " in them"}, so a board that kept growing is understated there
          ({report.sim.board_limit.games === 1 ? "game" : "games"} {report.sim.board_limit.examples.join(", ")}, numbered from 0,
          seed {report.settings.seed}).
        </p>
      )}
    </section>
  );
}

function BracketPanel({ report }: { report: Report }) {
  const ck = report.check;
  const b = ck.bracket;
  const sev = b.relation === "higher" ? "warning" : b.relation === "same" ? "ok" : "info";
  const label = b.relation === "higher" ? "Above your bracket" : b.relation === "same" ? "Fits your bracket" : b.relation === "lower" ? "Your bracket" : "Estimated";
  const byId = Object.fromEntries(ck.milestones.map((m) => [m.id, m]));
  const turns = Object.values(b.min_turns).sort((x, y) => x - y);
  return (
    <section className="panel stack">
      <div className="verdict">
        <Badge severity={sev} label={label} />
        <div>
          <div className="big">Plays like at least bracket {b.estimate} ({b.name})</div>
          <div>{b.headline}</div>
        </div>
      </div>
      {b.reasons.length > 0 ? (
        <ul style={{ margin: 0 }}>
          {b.reasons.map((r) => (
            <li key={r.area}>
              <strong>Bracket {r.bracket}+</strong>: {r.text}
              {r.cards.length > 0 && <span className="muted"> {r.cards.slice(0, 15).join("; ")}{r.cards.length > 15 ? ` and ${r.cards.length - 15} more` : ""}</span>}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted" style={{ margin: 0 }}>Nothing in the list or its speed pushes it above bracket 1.</p>
      )}
      {b.speed.measured && (
        <details>
          <summary>How fast the deck wins, against each bracket</summary>
          <p className="muted">
            Wins counted: {winsCounted(b.speed.win_milestones, b.speed.kill_clock)}. Each game counts the first of these it reaches.
            A bracket is too fast when the deck wins within that bracket's turns in {b.speed.too_fast_pct}% of games or more. Nobody
            blocks or interacts in a goldfish, so this is how early the deck can threaten to win.
            {b.speed.won_pct !== undefined && ` ${pct(b.speed.won_pct)} of games won within the horizon`}
            {b.speed.won_pct && b.speed.win_milestones.length && b.speed.kill_clock
              ? `, ${pct(b.speed.first_by_kill_pct)} of them by the kill clock first.`
              : b.speed.won_pct !== undefined ? "." : ""}
          </p>
          <div className="table-wrap">
            <table className="speed-table">
              <thead><tr><th>Bracket</th><th className="num">Wizards: play at least</th><th className="num">Win by then</th><th>For this bracket</th></tr></thead>
              <tbody>
                {b.speed.rows.map((r) => (
                  <tr key={r.bracket}>
                    <td>{r.bracket}: {b.names[String(r.bracket)]}</td>
                    <td className="num">{r.turns} turns</td>
                    <td className="num">{pct(r.win_by_pct)}</td>
                    <td className={r.too_fast ? "too-fast" : ""}>{r.too_fast ? "too fast" : "fine"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {b.early_combos.measured && <EarlyCombos early={b.early_combos} />}
        </details>
      )}
      {b.combos.length > 0 && (
        <details>
          <summary>{b.combos.length} two-card combo{b.combos.length > 1 ? "s" : ""} in the list</summary>
          <p className="muted">
            Wizards' bracket rules are about two-card infinite combos. Infinite combos and combos that win on their own are simulated;
            each is ready when its pieces are where Commander Spellbook says it starts, the conditions the tool can read hold, and
            the mana is there. Spellbook's own bracket tag is shown for information only.
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Combo</th><th>What it does</th>
                  {turns.map((t) => <th key={t} className="num">Ready by T{t}</th>)}
                  <th>Notes</th>
                </tr>
              </thead>
              <tbody>
                {b.combos.map((c) => {
                  const m = byId[`combo_${c.id}`];
                  return (
                    <tr key={c.id}>
                      <td><a href={c.url} target="_blank" rel="noreferrer">{c.cards.join(" + ")}</a></td>
                      <td>
                        {comboKind(c)}
                        {c.results.length > 0 && <><br /><span className="muted">{c.results.slice(0, 3).join(", ")}</span></>}
                        <br /><span className="muted">Spellbook tag: {c.tag_name}</span>
                      </td>
                      {turns.map((t) => <td key={t} className="num">{m ? pct(m.by_turn_pct[t - 1] ?? null) : ""}</td>)}
                      <td className="muted"><ComboNotes c={c} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </details>
      )}
      {b.notes.map((n) => <p key={n} className="muted" style={{ margin: 0 }}>{n}</p>)}
      <details>
        <summary>What the estimate can and cannot see</summary>
        <ul className="muted">{b.caveats.map((c) => <li key={c}>{c}</li>)}</ul>
      </details>
      {b.combos_checked && <p className="muted" style={{ margin: 0, fontSize: "0.85rem" }}>Combo data from Commander Spellbook (commanderspellbook.com). Not produced by or endorsed by Commander Spellbook.</p>}
    </section>
  );
}

function FindingCard({ f, experiments }: { f: Finding; experiments: Record<string, ExperimentRow> }) {
  return (
    <div className={`finding ${f.severity}`}>
      <div className="row">
        <Badge severity={f.severity} />
        <span className="muted">{AREA_LABEL[f.area] ?? f.area}</span>
      </div>
      <h3>{f.title}</h3>
      <p style={{ margin: 0 }}>{f.detail}</p>
      {(f.evidence.length > 0 || f.experiments.length > 0) && (
        <details>
          <summary>Evidence</summary>
          <ul>
            {f.evidence.map((e) => <li key={e}>{e}</li>)}
            {f.experiments.map((id) => experiments[id] && <li key={id}>tested: {experiments[id].title} ({experiments[id].description})</li>)}
          </ul>
          {f.threshold && <p className="muted" style={{ margin: "0.4rem 0 0", fontSize: "0.85rem" }}>Rule: {f.threshold}.</p>}
        </details>
      )}
    </div>
  );
}

function LandSweep({ report }: { report: Report }) {
  const ck = report.check;
  const byId = Object.fromEntries(ck.experiments.map((e) => [e.id, e]));
  const steps = [-2, -1, 0, 1, 2].filter((s) => s === 0 || byId[`lands_${s > 0 ? "+" : ""}${s}`]);
  if (steps.length < 2) return null;
  const lands = report.static.lands;
  const targeted = ck.milestones.filter((m) => m.target_turn);
  return (
    <section className="panel">
      <h2>Land count against your targets</h2>
      <p className="muted">
        Each point is your list with that many lands, played over the same shuffles. Added lands are basics; cut lands are replaced by a plain
        3 mana spell. Whiskers are 95% intervals on the change.
        {report.settings.land_count_wanted ? ` You want ${report.settings.land_count_wanted} lands, so the check suggests nothing outside that unless a milestone is off track.` : ""}
      </p>
      <div className="ms-grid">
        {targeted.map((m) => {
          const points: SweepPoint[] = steps.map((s) => {
            if (s === 0) return { label: `${lands} (yours)`, value: m.by_target_pct ?? 0, ci: null, base: true };
            const e = byId[`lands_${s > 0 ? "+" : ""}${s}`];
            const ot = e.milestones.find((r) => r.id === m.id)!.on_track!;
            return { label: `${lands + s}`, value: ot.b, ci: ot.ci95, base: false };
          });
          return (
            <div key={m.id}>
              <ChartOrTable
                title={`${m.label} by T${m.target_turn}`}
                chart={<SweepChart points={points} bar={ck.on_track_pct} label={`${m.label}: on-track rate by land count`} />}
                table={
                  <table>
                    <thead><tr><th>Lands</th><th className="num">On track</th><th className="num">95% interval on the change</th></tr></thead>
                    <tbody>{points.map((p) => <tr key={p.label}><td>{p.label}</td><td className="num">{pct(p.value)}</td><td className="num">{p.ci ? `±${p.ci.toFixed(1)}` : ""}</td></tr>)}</tbody>
                  </table>
                }
              />
            </div>
          );
        })}
      </div>
    </section>
  );
}

function Stalls({ report }: { report: Report }) {
  const rows = report.check.turns.by_turn_pct;
  const series = Object.keys(STALL_COLOURS).filter((k) => rows[k]).map((k) => ({ label: k, values: rows[k], color: STALL_COLOURS[k] }));
  return (
    <section className="panel">
      <ChartOrTable
        title="Turns where nothing was cast, and why"
        chart={<StackedColumns series={series} unit="%" label="Share of games with nothing cast on each turn, by reason" />}
        table={
          <table>
            <thead><tr><th>Turn</th>{series.map((s) => <th key={s.label} className="num">{s.label}</th>)}<th className="num">Something cast</th></tr></thead>
            <tbody>
              {rows["something cast"].map((v, i) => (
                <tr key={i}><td>T{i + 1}</td>{series.map((s) => <td key={s.label} className="num">{pct(s.values[i])}</td>)}<td className="num">{pct(v)}</td></tr>
              ))}
            </tbody>
          </table>
        }
      />
      <p className="muted" style={{ marginTop: "0.5rem" }}>Share of games, per turn. Held cards are interaction and other cards a goldfish never casts.</p>
    </section>
  );
}

function Experiments({ report }: { report: Report }) {
  const ck = report.check;
  const targeted = ck.milestones.filter((m) => m.target_turn);
  if (!ck.experiments.length) return null;
  return (
    <section className="panel">
      <h2>What-if experiments</h2>
      <p className="muted">
        {ck.experiment_games.toLocaleString()} games each, paired with your list game by game. Each cell is the on-track rate with the change, and the
        change in points with its 95% interval. Bold changes are meaningful: at least {ck.heuristics.meaningful_pp} points and outside the interval.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Change</th>
              {targeted.map((m) => <th key={m.id} className="num">{m.label} by T{m.target_turn}<br /><span className="muted">yours: {pct(m.by_target_pct)}</span></th>)}
              <th>Other measurable effects</th>
            </tr>
          </thead>
          <tbody>
            {ck.experiments.map((e) => (
              <tr key={e.id}>
                <td><strong>{e.title}</strong><br /><span className="muted">{e.description}</span></td>
                {targeted.map((m) => {
                  const row = e.milestones.find((r) => r.id === m.id);
                  const ot = row?.on_track;
                  if (!ot) return <td key={m.id} />;
                  return (
                    <td key={m.id} className={`num${ot.meaningful ? " strong" : ""}`}>
                      {pct(ot.b)}<br />
                      <span className={ot.meaningful ? "" : "muted"}>{signed(ot.diff)} ±{ot.ci95.toFixed(1)}</span>
                    </td>
                  );
                })}
                <td className="muted">
                  {e.deck.filter((d) => d.meaningful).map((d) => `${d.metric}: ${d.a.toFixed(d.digits)} to ${d.b.toFixed(d.digits)}${d.unit === "%" ? "%" : ` ${d.unit}`}`).join("; ") || "none"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {ck.skipped_experiments.length > 0 && <p className="muted" style={{ marginTop: "0.5rem" }}>Not run: {ck.skipped_experiments.join("; ")}.</p>}
    </section>
  );
}

function StuckCards({ report }: { report: Report }) {
  const ck = report.check;
  const [held, setHeld] = useState(false);
  const rows = ck.stuck_cards.filter((r) => held || !r.held).filter((r) => r.stuck_pct >= 0.1).slice(0, 25);
  return (
    <section className="panel">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h2 style={{ margin: 0 }}>Cards that sit in hand</h2>
        <label style={{ flexDirection: "row", alignItems: "center" }}>
          <input type="checkbox" checked={held} onChange={(e) => setHeld(e.target.checked)} /> include held interaction
        </label>
      </div>
      <p className="muted">Drawn by turn {ck.focus_turn} but not yet cast by then. These are the cards most likely to be the brick in a slow game.</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th>Card</th><th>Role</th><th className="num">Mana value</th><th className="num">Stuck in hand</th><th className="num">Drawn by T{ck.focus_turn}</th><th className="num">Cast when drawn</th><th className="num">Average wait</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.name}>
                <td>{r.name}{r.tier === 1 ? <span className="muted"> (Tier 1)</span> : null}</td>
                <td>{ROLE_LABEL[r.role] ?? r.role}{r.held ? <span className="muted"> (held)</span> : null}</td>
                <td className="num">{r.mana_value}</td>
                <td className="num">{pct(r.stuck_pct)}</td>
                <td className="num">{pct(r.drawn_pct)}</td>
                <td className="num">{r.held ? "never" : pct(r.cast_when_drawn_pct)}</td>
                <td className="num">{r.avg_turns_waiting === null ? "" : `${r.avg_turns_waiting.toFixed(1)} turns`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Roles({ report }: { report: Report }) {
  const ck = report.check;
  return (
    <section className="panel">
      <h2>Your hand on turn {ck.focus_turn}, by card type</h2>
      <p className="muted">How many cards of each kind are still in hand at the end of turn {ck.focus_turn}. A kind that piles up is the one causing bricks.</p>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Kind</th><th className="num">In deck</th><th className="num">In hand, on average</th><th className="num">2 or more in hand</th></tr></thead>
          <tbody>
            {ck.roles.map((r) => (
              <tr key={r.role}>
                <td>{r.role === "land" ? "lands (not yet played)" : r.label}{r.held ? <span className="muted"> (held, never cast)</span> : null}</td>
                <td className="num">{r.count}</td>
                <td className="num">{r.avg_in_hand.toFixed(2)}</td>
                <td className="num">{pct(r.two_plus_in_hand_pct)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Method({ report }: { report: Report }) {
  const s = report.settings;
  const ck = report.check;
  const download = () => {
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${report.deck.name.replace(/[^\w.-]+/g, "_")}_check_seed${s.seed}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  };
  const tiers = report.static.tiers;
  const read = report.static.text_read;
  return (
    <section className="panel stack">
      <h2>How this was measured</h2>
      <p>
        Seed <strong>{s.seed}</strong>, {s.iterations.toLocaleString()} games, {s.horizon_turns} turns each, {s.game === "multiplayer" ? "multiplayer" : "two player"}
        {s.elapsed_seconds ? `, ${s.elapsed_seconds}s` : ""}. Enter the same seed to repeat this run exactly.
      </p>
      <ul className="muted">
        <li>{s.mulligan_policy}</li>
        <li>{s.land_policy}</li>
        <li>{s.cast_policy}</li>
        {s.combat_policy && <li>{s.combat_policy}</li>}
        <li>Commander tax: {s.commander_tax}.</li>
        <li>Card modelling: {Object.entries(tiers).map(([t, n]) => (t === "0" ? `${n} unmatched` : `${n} at Tier ${t}`)).join(", ")} (Tier 1 means the card's text is ignored).</li>
        <li>
          Card text read: {read.full} of {read.cards} non-basic cards in full, {read.partial} in part, {read.none} not at all (cast as
          generic stand-ins), counting copies.
          {read.none_names.length > 0 && <> Not read: {read.none_names.join(", ")}.</>}
          {read.partial_names.length > 0 && <> Read in part: {read.partial_names.join(", ")}.</>}
        </li>
      </ul>
      {ck.caveats.map((c) => <p key={c} className="muted">{c}</p>)}
      <div><button className="btn" onClick={download}>Download the full report (JSON)</button></div>
    </section>
  );
}

export function ReportView({ report, onEdit }: { report: Report; onEdit: () => void }) {
  const ck = report.check;
  const experiments = useMemo(() => Object.fromEntries(ck.experiments.map((e) => [e.id, e])), [ck.experiments]);
  const sev = ck.verdict.status === "on_track" ? "ok" : ck.verdict.status === "off_track" ? "problem" : "warning";
  return (
    <div className="stack">
      {report.advice && <AdviceView advice={report.advice} />}
      <BracketPanel report={report} />
      <section className="panel">
        <div className="verdict">
          <Badge severity={sev} label={ck.verdict.status === "on_track" ? "On track" : ck.verdict.status === "off_track" ? "Off track" : "No targets"} />
          <div>
            <div className="big">{ck.verdict.headline}</div>
            <div className="muted">
              {report.deck.name}{report.deck.commanders.length ? `, led by ${report.deck.commanders.join(" and ")}` : ""}. The diagnosis looks at turn {ck.focus_turn}: {ck.focus_reason}.
            </div>
            <div className="muted">
              On track means reached by the target turn in at least {ck.on_track_pct}% of games ({ck.on_track_basis}).
            </div>
          </div>
        </div>
        <div className="row" style={{ marginTop: "0.6rem" }}>
          <button className="btn" onClick={onEdit}>Change strategy or settings</button>
        </div>
      </section>

      <div className="ms-grid">
        {ck.milestones.filter((m) => !m.auto).map((m) => <MilestoneCard key={m.id} m={m} bar={ck.on_track_pct} />)}
      </div>

      <KillClockPanel report={report} />

      <section className="panel">
        <h2>What is holding the deck back</h2>
        {ck.findings.map((f, i) => <FindingCard key={`${f.area}-${i}`} f={f} experiments={experiments} />)}
      </section>

      <LandSweep report={report} />
      <Experiments report={report} />
      <Stalls report={report} />
      <Roles report={report} />
      <StuckCards report={report} />
      <Method report={report} />
    </div>
  );
}
