import { useEffect, useRef, useState } from "react";
import { api, ApiError, looksLikeUrl } from "./api";
import { GoalPicker } from "./GoalPicker";
import type { DeckIn, DeckSummary, Goal, PasteNeeded, SiteRow, Status } from "./types";
import { Badge, ErrorNote } from "./ui";

interface Props {
  deckIn: DeckIn;
  deck: DeckSummary | null;
  cardsReady: boolean;
  onLoad: (deckIn: DeckIn) => Promise<void>;
  onNext: () => void;
  status: Status | null;
  /** "1" to "5", "unsure", or "" when not picked yet. */
  bracketChoice: string;
  onPickBracket: (choice: string) => void;
  /** What the player wants to find out, or "" when not picked yet. */
  goalChoice: Goal | "";
  onPickGoal: (goal: Goal) => void;
  aimBracket: number | null;
  onAimBracket: (bracket: number | null) => void;
}

/** The player's bracket (required), with what the list alone says about it. */
function BracketPicker({ deck, status, choice, onPick }: { deck: DeckSummary; status: Status; choice: string; onPick: (c: string) => void }) {
  const hints = deck.bracket_hints;
  const picked = choice !== "" && choice !== "unsure" ? Number(choice) : null;
  const combosNote = hints.combos_checked
    ? null
    : status.combos === "loading" || status.combos === "refreshing"
      ? "Two-card combos are not listed yet: the Commander Spellbook data is still loading. The check includes them."
      : `Two-card combos were not checked: ${status.combos_error ?? "no Commander Spellbook data"}.`;
  return (
    <div className="bracket-pick stack">
      <label>
        Your Commander bracket (required)
        <select value={choice} onChange={(e) => onPick(e.target.value)} aria-describedby="bracket-help">
          <option value="" disabled>Pick a bracket</option>
          {Object.entries(status.brackets).map(([b, pct]) => {
            const turns = status.bracket_min_turns[b];
            return (
              <option key={b} value={b}>
                {b}: {status.bracket_names[b]} ({turns ? `play at least ${turns} turns` : "any turn"}; on track at {pct}% of games)
              </option>
            );
          })}
          <option value="unsure">Not sure: judge the deck against the bracket the check estimates</option>
        </select>
      </label>
      <p id="bracket-help" className="muted" style={{ margin: 0 }}>
        The bracket you would declare at the table. It sets how reliably the deck must hit its targets. After the run, the
        check says which bracket the deck plays like, from Wizards of the Coast's criteria (how early it can win, Game
        Changers, mass land denial, extra turns and two-card infinite combos), and why.
      </p>
      {hints.reasons.length > 0 ? (
        <div className={`notice${picked !== null && hints.floor > picked ? " error" : ""}`}>
          <strong>
            From the list alone, the deck is at least bracket {hints.floor} ({status.bracket_names[String(hints.floor)]})
            {picked !== null && hints.floor > picked ? `, above the bracket ${picked} you picked` : ""}.
          </strong>
          <ul style={{ margin: "0.3rem 0 0" }}>
            {hints.reasons.map((r) => (
              <li key={r.area}>
                {r.text}
                {r.cards.length > 0 && <span className="muted"> {r.cards.slice(0, 15).join("; ")}{r.cards.length > 15 ? ` and ${r.cards.length - 15} more` : ""}</span>}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="muted" style={{ margin: 0 }}>
          No Game Changers, mass land denial, extra turns{hints.combos_checked ? " or two-card infinite combos" : ""} in the list. Its speed is measured by the check.
        </p>
      )}
      {combosNote && <p className="muted" style={{ margin: 0 }}>{combosNote}</p>}
    </div>
  );
}

export function DeckStep({ deckIn, deck, cardsReady, onLoad, onNext, status, bracketChoice, onPickBracket, goalChoice, onPickGoal, aimBracket,
  onAimBracket }: Props) {
  const [url, setUrl] = useState("");
  const [text, setText] = useState(deckIn.text);
  const [name, setName] = useState(deckIn.name);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paste, setPaste] = useState<PasteNeeded | null>(null);
  const [notes, setNotes] = useState<string[]>([]);
  const [sites, setSites] = useState<SiteRow[]>([]);
  const pasteRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    api.sites().then(setSites).catch(() => setSites([]));
  }, []);

  const load = async (next: DeckIn) => {
    setBusy(true);
    setError(null);
    try {
      await onLoad(next);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const doImport = async () => {
    setError(null);
    setPaste(null);
    setNotes([]);
    if (!looksLikeUrl(url)) {
      setError("That does not look like a link. Paste the deck's text in the box below instead.");
      return;
    }
    setBusy(true);
    try {
      const res = await api.importUrl(url.trim());
      if (res.kind === "paste") {
        setPaste(res);
        setTimeout(() => pasteRef.current?.focus(), 50);
        return;
      }
      setText(res.text);
      setName(res.name);
      setNotes([`Imported from ${res.site}.`, ...res.notes]);
      await onLoad({ text: res.text, name: res.name, commanders: [], role_overrides: {} });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const setCommanders = (list: string[]) => load({ ...deckIn, commanders: list.filter(Boolean) });

  const legality = deck?.warnings.filter((w) => w.kind === "legality") ?? [];
  const other = deck?.warnings.filter((w) => !["legality", "unmatched"].includes(w.kind)) ?? [];

  return (
    <div className="stack">
      <section className="panel">
        <h2>1. Your deck</h2>
        <p className="muted">Import from a deck site, or paste a decklist exported from anywhere.</p>
        <div className="row">
          <label style={{ flex: 1, minWidth: 260 }}>
            Deck link
            <input type="url" value={url} placeholder="https://archidekt.com/decks/123456" onChange={(e) => setUrl(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && doImport()} />
          </label>
          <button className="btn primary" onClick={doImport} disabled={busy || !url.trim() || !cardsReady} style={{ alignSelf: "flex-end" }}>
            Import
          </button>
        </div>
        <details style={{ marginTop: "0.5rem" }}>
          <summary>Which sites can I import from?</summary>
          <table style={{ marginTop: "0.4rem" }}>
            <thead><tr><th>Site</th><th>How</th><th>Notes</th></tr></thead>
            <tbody>
              {sites.map((s) => (
                <tr key={s.site}>
                  <td>{s.site}</td>
                  <td>{s.import === "link" ? "Paste the link" : "Paste the deck text"}</td>
                  <td className="muted">{s.note || s.example}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
        {paste && (
          <div className="notice" style={{ marginTop: "0.8rem" }} role="status">
            <strong>{paste.site}: paste the deck instead.</strong> <span className="muted">{paste.reason}</span>
            <ol style={{ margin: "0.4rem 0 0" }}>
              {paste.steps.map((s) => <li key={s}>{s}</li>)}
            </ol>
          </div>
        )}
        {notes.length > 0 && (
          <ul className="muted" style={{ margin: "0.6rem 0 0" }}>{notes.map((n) => <li key={n}>{n}</li>)}</ul>
        )}
      </section>

      <section className="panel">
        <div className="row" style={{ alignItems: "flex-end" }}>
          <label style={{ minWidth: 240 }}>
            Deck name
            <input type="text" value={name} onChange={(e) => setName(e.target.value)} />
          </label>
        </div>
        <label style={{ display: "flex", marginTop: "0.6rem" }}>
          Decklist (one card per line, like "1 Sol Ring"; mark the commander with a "Commander" heading or pick it after loading)
          <textarea ref={pasteRef} className="mono" value={text} onChange={(e) => setText(e.target.value)} spellCheck={false}
            placeholder={"Commander\n1 Grand Arbiter Augustin IV\nDeck\n1 Sol Ring\n1 Arcane Signet\n..."} />
        </label>
        <div className="row" style={{ marginTop: "0.6rem" }}>
          <button className="btn primary" disabled={busy || !text.trim() || !cardsReady}
            onClick={() => load({
              text,
              name: name || "deck",
              // keep choices made after the last load when those cards are still in the list
              commanders: deckIn.commanders.filter((c) => text.includes(c)),
              role_overrides: Object.fromEntries(Object.entries(deckIn.role_overrides).filter(([c]) => text.includes(c))),
            })}>
            {deck ? "Reload list" : "Load list"}
          </button>
          {!cardsReady && <span className="muted">Waiting for card data...</span>}
        </div>
        <ErrorNote error={error} />
      </section>

      {deck && (
        <section className="panel stack">
          <h2>{deck.name}</h2>
          <div className="row">
            <span>{deck.total} cards</span>
            <span className="muted">library {deck.library_size}</span>
            <span className="muted">colour identity {deck.identity}</span>
            <span className="muted">{deck.static.lands} lands{deck.static.mdfc_lands ? ` + ${deck.static.mdfc_lands} modal double faced` : ""}</span>
          </div>
          <div className="row">
            <label>
              Commander
              <select value={deck.commanders[0] ?? ""} onChange={(e) => setCommanders([e.target.value, deck.commanders[1] ?? ""])}>
                <option value="">(none)</option>
                {deck.commander_candidates.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </label>
            <label>
              Partner or background (optional)
              <select value={deck.commanders[1] ?? ""} onChange={(e) => setCommanders([deck.commanders[0] ?? "", e.target.value])} disabled={!deck.commanders[0]}>
                <option value="">(none)</option>
                {deck.commander_candidates.filter((c) => c !== deck.commanders[0]).map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </label>
          </div>
          {deck.commanders.length === 0 && (
            <div className="notice"><Badge severity="warning" /> No commander identified: pick one above, or the deck runs with no command zone.</div>
          )}
          {deck.unmatched.length > 0 && (
            <div className="notice error">
              <strong>{deck.unmatched.length} card name{deck.unmatched.length > 1 ? "s" : ""} not found.</strong> They stay in the library as blanks that are never cast. Fix the spelling and reload:
              <ul style={{ margin: "0.3rem 0 0" }}>
                {deck.unmatched.map((u) => (
                  <li key={`${u.line}-${u.name}`}>
                    line {u.line}: {u.name}
                    {u.suggestions.length > 0 && <span className="muted"> (did you mean {u.suggestions.join(", ")}?)</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {legality.length > 0 && (
            <div className="notice">
              <Badge severity="warning" label="Not a legal Commander deck" /> The simulation still runs:
              <ul style={{ margin: "0.3rem 0 0" }}>{legality.map((w) => <li key={w.message}>{w.message}</li>)}</ul>
            </div>
          )}
          {other.length > 0 && (
            <details>
              <summary>{other.length} note{other.length > 1 ? "s" : ""} about the list</summary>
              <ul>{other.map((w) => <li key={w.message} className="muted">[{w.kind}] {w.message}</li>)}</ul>
            </details>
          )}
          {status && <BracketPicker deck={deck} status={status} choice={bracketChoice} onPick={onPickBracket} />}
          {status && <GoalPicker choice={goalChoice} onPick={onPickGoal} aim={aimBracket} onAim={onAimBracket} names={status.bracket_names} />}
          <div className="row">
            <button className="btn primary" onClick={onNext} disabled={bracketChoice === "" || goalChoice === ""}>Next: your strategy</button>
            {(bracketChoice === "" || goalChoice === "") && (
              <span className="muted">
                {bracketChoice === "" && goalChoice === "" ? "Pick a bracket (or Not sure) and what you want to find out, to go on."
                  : bracketChoice === "" ? "Pick a bracket, or Not sure, to go on." : "Pick what you want to find out, to go on."}
              </span>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
