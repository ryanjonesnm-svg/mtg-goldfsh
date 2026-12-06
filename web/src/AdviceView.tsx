import type { Advice, AdviceMeasures, AdviceMetric, Recommendation, Severity } from "./types";
import { Badge } from "./ui";

const KIND: Record<Recommendation["kind"], { label: string; severity: Severity }> = {
  cut: { label: "Cut", severity: "warning" },
  swap: { label: "Swap", severity: "warning" },
  add: { label: "Could add", severity: "info" },
  result: { label: "Result", severity: "ok" },
  warning: { label: "Warning", severity: "problem" },
  info: { label: "Info", severity: "info" },
  keep: { label: "Keep", severity: "ok" },
};

const BASIS_LABEL: Record<string, string> = {
  rule: "Bracket rules",
  measured: "Measured",
  check: "From the deck check",
  "not simulated": "Not simulated",
};

/** "wins by T8: 41.2% to 30.5% of games (-10.7 points, +/- 1.9)", as the text report says it. */
export function changeText(m: AdviceMetric): string {
  if (m.unit === "%") return `${m.metric}: ${m.a.toFixed(1)}% to ${m.b.toFixed(1)}% of games (${m.diff > 0 ? "+" : ""}${m.diff.toFixed(1)} points, +/- ${m.ci95.toFixed(1)})`;
  return `${m.metric}: ${m.a.toFixed(2)} to ${m.b.toFixed(2)} (${m.diff > 0 ? "+" : ""}${m.diff.toFixed(2)} turns, +/- ${m.ci95.toFixed(2)})`;
}

function metrics(m: AdviceMeasures): AdviceMetric[] {
  return [m.win_turn, m.win_by, m.early_combo, ...m.milestones].filter((x): x is AdviceMetric => !!x);
}

function RecCard({ r }: { r: Recommendation }) {
  const k = KIND[r.kind];
  return (
    <div className={`finding ${k.severity}`}>
      <div className="row">
        <Badge severity={k.severity} label={k.label} />
        <span className="muted" title={r.basis_text}>{BASIS_LABEL[r.basis] ?? r.basis}</span>
      </div>
      <h3>{r.title}</h3>
      <p style={{ margin: 0 }}>{r.detail}</p>
      {r.cards.length > 0 && (
        <div className="chips" style={{ marginTop: "0.5rem" }}>{r.cards.map((c) => <span className="chip" key={c}>{c}</span>)}</div>
      )}
    </div>
  );
}

function Tiles({ advice }: { advice: Advice }) {
  const { bracket, speed, consistency: c } = advice.scorecard;
  const at = speed.at_estimate;
  return (
    <div className="advice-tiles">
      <div className="ms-card">
        <div className="sub">Plays like</div>
        <div className="hero">Bracket {bracket.estimate}</div>
        <div className="sub">{bracket.name}{bracket.stated !== null ? `; you picked ${bracket.stated}` : ""}</div>
      </div>
      <div className="ms-card">
        <div className="sub">Speed</div>
        <div className="hero">{speed.measured ? (speed.median_win_turn ? `T${speed.median_win_turn}` : "Slow") : "n/a"}</div>
        <div className="sub">
          {!speed.measured ? "No win measured" : speed.median_win_turn ? "half of games won by then" : `won within ${speed.horizon} turns in ${speed.won_pct}% of games`}
          {at ? `; wins by T${at.turn} in ${at.pct}% (bracket ${at.bracket} limit ${at.limit}%)` : ""}
        </div>
      </div>
      <div className="ms-card">
        <div className="sub">Consistency</div>
        <div className="hero">{c.targeted ? `${c.on_track} of ${c.targeted}` : "n/a"}</div>
        <div className="sub">{c.targeted ? `milestones on track (at ${c.bar}% of games)` : "no milestone has a target turn"}</div>
      </div>
      <div className="ms-card">
        <div className="sub">Mana</div>
        <div className="hero">{c.colour_screw_pct}%</div>
        <div className="sub">colour screw by T{c.focus_turn}; screw {c.screw_pct}%, flood {c.flood_pct}%, mulligans {c.mulligan_pct}%</div>
      </div>
    </div>
  );
}

function SwapTable({ advice }: { advice: Advice }) {
  const rows = advice.swaps ?? [];
  if (!rows.length) return null;
  const lower = advice.goal === "lower";
  return (
    <details>
      <summary>
        Cards measured one at a time ({rows.length}, {advice.swap_games?.toLocaleString()} games each,{" "}
        {lower ? "each cut for a plain card of the same job" : "each cut for a blank card of the same cost"})
      </summary>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Card</th><th>{lower ? "Why it was measured" : "Sits in hand"}</th><th>What changed without it</th></tr></thead>
          <tbody>
            {rows.map((r) => {
              const moved = metrics(r.measures).filter((m) => m.effect !== 0);
              return (
                <tr key={r.card}>
                  <td>
                    {r.card}{r.milestone_card ? " (milestone card)" : ""}
                    {r.fully_read === false && <div className="sub">text partly read: only what the simulator models of it is measured</div>}
                  </td>
                  <td className="muted">{lower ? r.why_measured : `${r.stuck_pct}% of games${r.dead_weight ? "; nothing got worse without it" : ""}`}</td>
                  <td>{moved.length ? <ul style={{ margin: 0, paddingLeft: "1.1rem" }}>{moved.map((m) => <li key={m.metric}>{changeText(m)}</li>)}</ul>
                    : <span className="muted">no measure moved outside its 95% interval</span>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function PlanTable({ advice }: { advice: Advice }) {
  const plan = advice.plan;
  if (!plan) return null;
  return (
    <details open>
      <summary>The cut list, played together ({plan.games.toLocaleString()} games, {plan.rounds} list{plan.rounds > 1 ? "s" : ""} tried)</summary>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Cut</th><th>Because</th><th>Played with in its slot</th></tr></thead>
          <tbody>
            {plan.cuts.map((c) => (
              <tr key={c.card}>
                <td>{c.card}{c.milestone_card ? " (milestone card)" : ""}</td>
                <td>{c.rule ? "Bracket rules: " : "Speed: "}{c.why}</td>
                <td className="muted">{c.replaced_by}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

export function AdviceView({ advice }: { advice: Advice }) {
  const upTo = advice.goal === "power" && advice.target_bracket > advice.scorecard.bracket.estimate;
  const aim = advice.goal === "lower" ? `Aiming for bracket ${advice.target_bracket} (${advice.target_name}): ${advice.target_reason}.`
    : advice.goal !== "assess" ? `${upTo ? "Up to" : "Within"} bracket ${advice.target_bracket} (${advice.target_name}): ${advice.target_reason}.` : null;
  return (
    <section className="panel">
      <div className="sub">You asked</div>
      <h2 style={{ marginTop: "0.1rem" }}>{advice.label}</h2>
      {aim && <p className="muted" style={{ marginTop: 0 }}>{aim}</p>}
      <Tiles advice={advice} />
      <ul className="muted">{advice.scorecard.lines.map((l) => <li key={l}>{l}</li>)}</ul>
      <h3>Recommendations</h3>
      {advice.recommendations.length ? advice.recommendations.map((r, i) => <RecCard key={`${r.kind}-${i}`} r={r} />)
        : <p className="muted">Nothing to change that the tool can see.</p>}
      <PlanTable advice={advice} />
      <SwapTable advice={advice} />
      <details>
        <summary>How this was worked out</summary>
        <ul className="muted">{advice.method.map((m) => <li key={m}>{m}</li>)}</ul>
        <p className="muted" style={{ margin: 0 }}>Seed {advice.seed}: enter it again on the strategy step to get the same numbers.</p>
      </details>
    </section>
  );
}
