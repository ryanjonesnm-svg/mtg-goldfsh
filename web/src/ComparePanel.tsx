import { useState } from "react";
import { api, ApiError, looksLikeUrl, waitFor } from "./api";
import type { CompareResult, DeckIn, Job, SettingsIn } from "./types";
import { ErrorNote, Progress, pct, signed } from "./ui";

export function ComparePanel({ deckA, settings }: { deckA: DeckIn; settings: SettingsIn }) {
  const [source, setSource] = useState("");
  const [name, setName] = useState("Deck B");
  const [job, setJob] = useState<Job<unknown> | null>(null);
  const [result, setResult] = useState<CompareResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  const run = async () => {
    setError(null);
    setNote(null);
    setResult(null);
    try {
      let text = source;
      let nm = name;
      if (looksLikeUrl(source)) {
        const res = await api.importUrl(source.trim());
        if (res.kind === "paste") {
          setNote(`${res.site}: ${res.reason} Paste the deck's text instead.`);
          return;
        }
        text = res.text;
        nm = res.name;
        setName(res.name);
      }
      // Deck B keeps A's commander when the same card is in B's list (pastes often do not mark it).
      const commanders = deckA.commanders.filter((c) => text.includes(c));
      const started = await api.startCompare(deckA, { text, name: nm, commanders, role_overrides: {} }, settings);
      setJob(started);
      setResult(await waitFor(started, setJob));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setJob(null);
    }
  };

  return (
    <div className="stack">
      <section className="panel stack">
        <h2>Compare with another version</h2>
        <p className="muted">
          Both lists are shuffled identically in every game, so the difference you see comes from the cards you changed, not from luck.
          Uses the milestones and settings from the strategy step.
        </p>
        <label style={{ display: "flex" }}>
          Deck B: a link, or the pasted list
          <textarea className="mono" style={{ minHeight: "9rem" }} value={source} onChange={(e) => setSource(e.target.value)} spellCheck={false} />
        </label>
        <div className="row" style={{ alignItems: "flex-end" }}>
          <label>
            Name
            <input type="text" value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <button className="btn primary" onClick={run} disabled={!source.trim() || job !== null}>Compare</button>
        </div>
        <Progress job={job} label="Comparing" />
        <ErrorNote error={error} />
        {note && <div className="notice">{note}</div>}
      </section>

      {result && (
        <section className="panel stack">
          <h2>{result.name_a} (A) against {result.name_b} (B)</h2>
          <p className="muted">
            {result.comparison.paired ? "Paired: same shuffles game by game." : "Not paired: the libraries differ in size, so the intervals are wider."}{" "}
            Seed {result.settings.seed}, {result.settings.iterations.toLocaleString()} games each.
          </p>
          <p>
            <strong>Only in A:</strong> {result.diff.only_in_a.map(([n, q]) => (q > 1 ? `${q}x ${n}` : n)).join(", ") || "nothing"}
            <br />
            <strong>Only in B:</strong> {result.diff.only_in_b.map(([n, q]) => (q > 1 ? `${q}x ${n}` : n)).join(", ") || "nothing"}
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Milestone</th><th className="num">A by target</th><th className="num">B by target</th><th className="num">Average turn, B minus A</th><th className="num">Per game: B earlier / same / later</th></tr>
              </thead>
              <tbody>
                {result.comparison.milestones.map((m, i) => {
                  const a = result.status_a[i];
                  const b = result.status_b[i];
                  return (
                    <tr key={m.id}>
                      <td>{m.label}{a.target_turn ? ` (${a.target_text || `T${a.target_turn}`})` : ""}</td>
                      <td className="num">{a.target_turn ? pct(a.by_target_pct) : ""}</td>
                      <td className="num">{b.target_turn ? pct(b.by_target_pct) : ""}</td>
                      <td className={`num${m.turn.significant ? " strong" : ""}`}>{signed(m.turn.diff, 2)} ±{m.turn.ci95.toFixed(2)}</td>
                      <td className="num">{m.per_game ? `${m.per_game.b_earlier_pct}% / ${m.per_game.same_pct}% / ${m.per_game.b_later_pct}%` : ""}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Deck measure</th><th className="num">A</th><th className="num">B</th><th className="num">B minus A (95%)</th></tr></thead>
              <tbody>
                {result.comparison.deck.map((d) => (
                  <tr key={d.metric}>
                    <td>{d.metric}</td>
                    <td className="num">{d.a.toFixed(d.digits)}{d.unit === "%" ? "%" : ""}</td>
                    <td className="num">{d.b.toFixed(d.digits)}{d.unit === "%" ? "%" : ""}</td>
                    <td className={`num${d.significant ? " strong" : ""}`}>{signed(d.diff, d.digits)} ±{d.ci95.toFixed(d.digits)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">Bold: the interval excludes zero, so the difference is unlikely to be noise.</p>
        </section>
      )}
    </div>
  );
}
