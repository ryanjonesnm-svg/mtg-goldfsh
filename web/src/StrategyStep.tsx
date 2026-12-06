import { useMemo, useState } from "react";
import { GOAL_LABEL } from "./GoalPicker";
import type { DeckIn, DeckSummary, Milestone, MilestoneType, SettingsIn } from "./types";
import { ErrorNote, ROLE_LABEL } from "./ui";
import { formatWholeRange, parseWholeRange } from "./wholeRange";

interface Props {
  deck: DeckSummary;
  deckIn: DeckIn;
  settings: SettingsIn;
  setSettings: (s: SettingsIn) => void;
  onOverride: (card: string, role: string) => Promise<void>;
  onRun: () => void;
  running: boolean;
  error: string | null;
  /** On-track bar by Commander bracket, from the server. */
  brackets: Record<string, number>;
  bracketNames: Record<string, string>;
  /** Back to the deck step, where the bracket is picked. */
  onChangeBracket: () => void;
}

// Combo milestones are added by the check from Commander Spellbook data, not written by hand.
const TYPE_LABEL: Record<Exclude<MilestoneType, "combo">, string> = {
  cast: "Cast one of these cards",
  mana_available: "Have this much mana",
  all_on_battlefield: "Have all of these on the battlefield",
  any_on_battlefield: "Have any of these on the battlefield",
  some_on_battlefield: "Have at least some of these on the battlefield",
  count_type: "Have this many permanents of a type",
};

const CARD_TYPES: MilestoneType[] = ["cast", "all_on_battlefield", "any_on_battlefield", "some_on_battlefield"];
const BATTLEFIELD_TYPES: MilestoneType[] = ["all_on_battlefield", "any_on_battlefield", "some_on_battlefield"];

/** Why a milestone marked as how the deck wins is reached by the commander alone, or null.
 * The server says the same after the run (goldfish.brackets.speed.commander_alone_notes). */
function commanderAlone(m: Milestone, commanders: string[]): string | null {
  if (!m.win || m.auto) return null;
  const cards = m.cards ?? [];
  const cmd = cards.filter((c) => commanders.includes(c)).length;
  const hit = m.type === "cast" || m.type === "any_on_battlefield" ? cmd > 0
    : m.type === "some_on_battlefield" ? cmd >= (m.count ?? 1)
    : m.type === "all_on_battlefield" ? cards.length > 0 && cmd === cards.length
    : false;
  if (!hit) return null;
  return `Your commander alone ${m.type === "cast" ? "being cast" : "on the battlefield"} reaches this, so every game where it comes down `
    + "would count as a win in the bracket speed. If the deck wins another way (combat, say), make this a step in the strategy.";
}

const isWhole = (n: number | undefined) => n !== undefined && Number.isInteger(n);

function slug(label: string, taken: Set<string>): string {
  const base = label.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || "milestone";
  let id = base;
  for (let i = 2; taken.has(id); i++) id = `${base}_${i}`;
  return id;
}

function CardPicker({ names, value, onChange }: { names: string[]; value: string[]; onChange: (v: string[]) => void }) {
  const [draft, setDraft] = useState("");
  const listId = useMemo(() => `cards-${Math.random().toString(36).slice(2)}`, []);
  const add = () => {
    const hit = names.find((n) => n.toLowerCase() === draft.trim().toLowerCase());
    if (hit && !value.includes(hit)) onChange([...value, hit]);
    setDraft("");
  };
  return (
    <div className="stack">
      <div className="chips">
        {value.map((c) => (
          <span className="chip" key={c}>
            {c}
            <button aria-label={`remove ${c}`} onClick={() => onChange(value.filter((x) => x !== c))}>x</button>
          </span>
        ))}
        {value.length === 0 && <span className="muted">no cards yet</span>}
      </div>
      <div className="row">
        <input type="text" list={listId} value={draft} placeholder="type a card name" onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }} style={{ minWidth: 260 }} />
        <datalist id={listId}>{names.map((n) => <option key={n} value={n} />)}</datalist>
        <button className="btn small" onClick={add} disabled={!names.some((n) => n.toLowerCase() === draft.trim().toLowerCase())}>Add card</button>
      </div>
    </div>
  );
}

function MilestoneEditor({ m, deck, target, onTarget, onChange, onRemove }: {
  m: Milestone; deck: DeckSummary; target: string; onTarget: (text: string) => void; onChange: (m: Milestone) => void; onRemove: () => void;
}) {
  const names = useMemo(() => {
    const permanentsOnly = BATTLEFIELD_TYPES.includes(m.type);
    return deck.cards.filter((c) => (permanentsOnly ? c.permanent : c.role !== "land")).map((c) => c.name).sort();
  }, [deck, m.type]);
  const setType = (type: MilestoneType) =>
    onChange({ ...m, type, count: type === m.type ? m.count : type === "some_on_battlefield" ? 2 : type === "count_type" ? 3 : m.count });
  const alone = commanderAlone(m, deck.commanders);
  return (
    <div className="ms-edit">
      <div className="row" style={{ alignItems: "flex-end" }}>
        <label style={{ flex: 1, minWidth: 220 }}>
          Milestone
          <input type="text" value={m.label} onChange={(e) => onChange({ ...m, label: e.target.value })} />
        </label>
        <label>
          What counts
          <select value={m.type} onChange={(e) => setType(e.target.value as MilestoneType)}>
            {Object.entries(TYPE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label>
          Want it by turn
          <input type="text" inputMode="numeric" value={target} placeholder="e.g. 5 or 4-6" size={9}
            aria-invalid={parseWholeRange(target) === "bad"} onChange={(e) => onTarget(e.target.value)} />
        </label>
        <label>
          This milestone is
          <select value={m.win ? "win" : "step"} onChange={(e) => onChange({ ...m, win: e.target.value === "win" })}>
            <option value="step">A step in the strategy</option>
            <option value="win">How the deck wins</option>
          </select>
        </label>
        <button className="btn small" onClick={onRemove} aria-label={`remove milestone ${m.label}`}>Remove</button>
      </div>
      {alone && <p className="muted" style={{ margin: "0.4rem 0 0" }}><strong>Check this:</strong> {alone}</p>}
      <div style={{ marginTop: "0.5rem" }}>
        {CARD_TYPES.includes(m.type) && (
          <CardPicker names={names} value={m.cards ?? []} onChange={(cards) => onChange({ ...m, cards })} />
        )}
        {m.type === "some_on_battlefield" && (
          <label style={{ marginTop: "0.5rem" }}>
            At least how many of them
            <input type="number" min={1} max={Math.max(1, (m.cards ?? []).length)} step={1} value={m.count ?? 2}
              onChange={(e) => onChange({ ...m, count: Number(e.target.value) })} />
          </label>
        )}
        {m.type === "mana_available" && (
          <label>
            Mana available at the start of your main phase
            <input type="number" min={1} max={40} step={1} value={m.amount ?? 4} onChange={(e) => onChange({ ...m, amount: Number(e.target.value) })} />
          </label>
        )}
        {m.type === "count_type" && (
          <div className="row">
            <label>
              How many
              <input type="number" min={1} max={30} step={1} value={m.count ?? 3} onChange={(e) => onChange({ ...m, count: Number(e.target.value) })} />
            </label>
            <label>
              Of type
              <select value={m.card_type ?? "creature"} onChange={(e) => onChange({ ...m, card_type: e.target.value })}>
                {["creature", "artifact", "enchantment", "planeswalker", "land", "token"].map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </label>
          </div>
        )}
      </div>
    </div>
  );
}

export function StrategyStep({ deck, deckIn, settings, setSettings, onOverride, onRun, running, error, brackets, bracketNames, onChangeBracket }: Props) {
  const set = (patch: Partial<SettingsIn>) => setSettings({ ...settings, ...patch });
  // The bar follows the player's bracket unless set by hand. Not sure: it comes
  // from the bracket the check estimates, so it is only known after the run.
  const bracketBar = settings.bracket !== null ? brackets[String(settings.bracket)] : null;
  const bar = settings.on_track_pct ?? bracketBar;
  const barRange = `${Math.min(...Object.values(brackets))} to ${Math.max(...Object.values(brackets))}%`;
  const barText = bar !== null
    ? `at least ${bar}% of games (${settings.on_track_pct !== null ? "set by hand" : `bracket ${settings.bracket}`})`
    : `the share of games the estimated bracket expects (${barRange}), as you are not sure of the bracket`;
  const setBar = (raw: string) => {
    const v = raw === "" ? null : Number(raw);
    set({ on_track_pct: v === null || v === bracketBar ? null : v });
  };
  const setMs = (i: number, m: Milestone) => set({ milestones: settings.milestones.map((x, k) => (k === i ? m : x)) });
  const addMs = (tpl: Partial<Milestone>) => {
    const taken = new Set(settings.milestones.map((m) => m.id));
    const label = tpl.label ?? "New milestone";
    set({ milestones: [...settings.milestones, { type: "cast", cards: [], target_turn: null, ...tpl, label, id: slug(label, taken) } as Milestone] });
  };
  // Targets and the land count are typed as text ("5" or "4-6"); a draft that
  // does not read as whole numbers stays on screen and blocks the run.
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const targetOf = (m: Milestone) => drafts[m.id] ?? formatWholeRange(m.target_from, m.target_turn);
  const setTarget = (i: number, m: Milestone, text: string) => {
    setDrafts((d) => ({ ...d, [m.id]: text }));
    const r = parseWholeRange(text);
    if (r !== "bad") setMs(i, { ...m, target_from: r && r[0] !== r[1] ? r[0] : null, target_turn: r ? r[1] : null });
  };
  const removeMs = (i: number) => {
    const id = settings.milestones[i].id;
    setDrafts(({ [id]: _gone, ...rest }) => rest);
    set({ milestones: settings.milestones.filter((_, k) => k !== i) });
  };
  const [landDraft, setLandDraft] = useState<string | null>(null);
  const landText = landDraft ?? (settings.land_range ? formatWholeRange(...settings.land_range) : "");
  const setLands = (text: string) => {
    setLandDraft(text);
    const r = parseWholeRange(text);
    if (r !== "bad") set({ land_range: r });
  };
  const problems: string[] = [];
  settings.milestones.forEach((m) => {
    const cards = m.cards ?? [];
    if (CARD_TYPES.includes(m.type) && !cards.length) problems.push(`"${m.label}" needs at least one card`);
    if (parseWholeRange(targetOf(m)) === "bad") problems.push(`"${m.label}": a target turn is a whole number or a range such as 4-6`);
    else if (m.target_turn !== null && ((m.target_from ?? m.target_turn) < 1 || m.target_turn > settings.horizon))
      problems.push(`"${m.label}" has a target outside turns 1 to ${settings.horizon}`);
    if (m.type === "some_on_battlefield" && cards.length && !(isWhole(m.count) && m.count! >= 1 && m.count! <= cards.length))
      problems.push(`"${m.label}" needs a whole number from 1 to ${cards.length} for how many of its cards`);
    if (m.type === "count_type" && !(isWhole(m.count) && m.count! >= 1)) problems.push(`"${m.label}" needs a whole number of permanents`);
    if (m.type === "mana_available" && !(isWhole(m.amount) && m.amount! >= 1)) problems.push(`"${m.label}" needs a whole amount of mana`);
  });
  const lands = parseWholeRange(landText);
  if (lands === "bad" || (lands && !(lands[0] >= 1 && lands[1] <= 99)))
    problems.push("the land count you want is a whole number or a range such as 36-38, from 1 to 99");
  if (bar !== null && !(bar >= 1 && bar <= 100)) problems.push("the on-track bar must be between 1 and 100% of games");
  const targeted = settings.milestones.filter((m) => m.target_turn !== null).length;
  const nonland = deck.cards.filter((c) => c.overridable).sort((a, b) => a.name.localeCompare(b.name));

  return (
    <div className="stack">
      <section className="panel">
        <h2>2. Your strategy</h2>
        <p className="muted">
          Say what the deck is trying to do and by which turn. The check measures how often the deck gets there in time,
          and on track means it does so in {barText}. Higher brackets expect more reliable decks.
          A target is one turn (5) or a range of turns (4-6); a range is judged at its last turn, and the report also shows its first.
        </p>
        <p className="muted">
          Each milestone is a step in the strategy or how the deck wins. The bracket estimate's speed counts only the ones marked as
          how the deck wins, plus the kill clock (every opponent out to combat and other damage), so a deck that wins in combat can
          leave every milestone as a step.
        </p>
        {settings.milestones.map((m, i) => (
          <MilestoneEditor key={m.id} m={m} deck={deck} target={targetOf(m)} onTarget={(t) => setTarget(i, m, t)}
            onChange={(x) => setMs(i, x)} onRemove={() => removeMs(i)} />
        ))}
        <div className="row">
          <span className="muted">Add:</span>
          {deck.commanders.length > 0 && (
            <button className="btn small" onClick={() => addMs({ label: "Commander cast", type: "cast", cards: [...deck.commanders] })}>Commander cast</button>
          )}
          <button className="btn small" onClick={() => addMs({ label: "Mana available", type: "mana_available", amount: 5 })}>Mana target</button>
          <button className="btn small" onClick={() => addMs({ label: "Key card cast", type: "cast", cards: [] })}>Key card cast</button>
          <button className="btn small" onClick={() => addMs({ label: "Key pieces out", type: "some_on_battlefield", cards: [], count: 2 })}>Key pieces out</button>
          <button className="btn small" onClick={() => addMs({ label: "Combo assembled", type: "all_on_battlefield", cards: [] })}>Combo assembled</button>
          <button className="btn small" onClick={() => addMs({ label: "Board presence", type: "count_type", card_type: "creature", count: 3 })}>Board presence</button>
        </div>
        {targeted === 0 && <p className="muted" style={{ marginTop: "0.6rem" }}>Give at least one milestone a target turn, or the check can only describe the deck, not judge it.</p>}
        <p className="muted" style={{ marginTop: "0.6rem" }}>
          Two-card combos in the list (from Commander Spellbook) are added by the check as win milestones of their own; you do not need to add them.
        </p>
      </section>

      <section className="panel">
        <h3>Settings</h3>
        <p style={{ marginTop: 0 }}>
          Bracket: {settings.bracket !== null ? `${settings.bracket} (${bracketNames[String(settings.bracket)] ?? ""})` : "not sure, so the check judges the deck against the bracket it estimates"}.{" "}
          <button className="linkish" onClick={onChangeBracket}>Change</button>
        </p>
        <p>
          You want to find out: {GOAL_LABEL[settings.goal].toLowerCase()}
          {settings.goal !== "assess" && (settings.goal_bracket !== null
            ? ` (${settings.goal === "lower" ? "down to" : settings.goal === "power" ? "within or up to" : "within"} bracket ${settings.goal_bracket})`
            : " (the advice picks the bracket)")}.{" "}
          <button className="linkish" onClick={onChangeBracket}>Change</button>
        </p>
        <div className="row" style={{ alignItems: "flex-end" }}>
          <label>
            On track means reached in
            <span className="row" style={{ gap: "0.3rem" }}>
              <input type="number" min={1} max={100} value={bar ?? ""} placeholder="estimate" onChange={(e) => setBar(e.target.value)} />
              <span>% of games</span>
            </span>
          </label>
          <label>
            Games to simulate
            <select value={settings.iterations} onChange={(e) => set({ iterations: Number(e.target.value) })}>
              {[2000, 5000, 10000, 25000, 50000].map((n) => <option key={n} value={n}>{n.toLocaleString()}</option>)}
            </select>
          </label>
          <label>
            Turns per game
            <input type="number" min={4} max={40} value={settings.horizon} onChange={(e) => set({ horizon: Number(e.target.value) })} />
          </label>
          <label>
            Game
            <select value={settings.game} onChange={(e) => set({ game: e.target.value as SettingsIn["game"] })}>
              <option value="multiplayer">Multiplayer (free first mulligan, everyone draws)</option>
              <option value="two_player">Two player</option>
            </select>
          </label>
          {settings.game === "two_player" && (
            <label>
              Seat
              <select value={settings.on_the_play ? "play" : "draw"} onChange={(e) => set({ on_the_play: e.target.value === "play" })}>
                <option value="play">On the play (skip first draw)</option>
                <option value="draw">On the draw</option>
              </select>
            </label>
          )}
          <label>
            Lands you want to run
            <input type="text" inputMode="numeric" value={landText} placeholder="any, e.g. 36-38" size={10}
              aria-invalid={lands === "bad"} onChange={(e) => setLands(e.target.value)} />
          </label>
          <label>
            Seed (blank for random)
            <input type="number" min={0} value={settings.seed ?? ""} onChange={(e) => set({ seed: e.target.value === "" ? null : Number(e.target.value) })} />
          </label>
        </div>
        {settings.on_track_pct !== null && (
          <p className="muted" style={{ marginTop: "0.6rem" }}>
            On-track bar set by hand; {bracketBar !== null ? `bracket ${settings.bracket} uses ${bracketBar}%` : "otherwise it comes from the estimated bracket"}.{" "}
            <button className="btn small" onClick={() => set({ on_track_pct: null })}>{bracketBar !== null ? `Use ${bracketBar}%` : "Use the estimate"}</button>
          </p>
        )}
        <p className="muted" style={{ marginTop: "0.6rem" }}>
          With a land count set (37, or a range such as 36-38), the check suggests no land count outside it unless a milestone is off
          track. The seed is always recorded in the report; enter it again to repeat a run exactly.
        </p>
      </section>

      <section className="panel">
        <details>
          <summary>Card roles ({nonland.length} spells). Change a role if the simulator misreads a card.</summary>
          <p className="muted" style={{ marginTop: "0.5rem" }}>
            Removal and interaction are held and never cast in a goldfish. A payoff is cast as soon as possible. Every card says which
            fidelity tier handled it: Tier 1 cards are plain N-drops with their text ignored.
          </p>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Card</th><th className="num">Tier</th><th>Role</th><th>What the simulator does with it</th></tr></thead>
              <tbody>
                {nonland.map((c) => (
                  <tr key={c.name}>
                    <td>{c.name}{c.commander ? " (commander)" : ""}</td>
                    <td className="num">{c.tier}</td>
                    <td>
                      <select value={deckIn.role_overrides[c.name] ?? ""} onChange={(e) => onOverride(c.name, e.target.value)} aria-label={`role for ${c.name}`}>
                        <option value="">{deckIn.role_overrides[c.name] ? "(automatic)" : `${ROLE_LABEL[c.role] ?? c.role} (automatic)`}</option>
                        {deck.overridable_roles.map((r) => <option key={r} value={r}>{ROLE_LABEL[r] ?? r}</option>)}
                      </select>
                    </td>
                    <td className="muted">{c.behaviour}{c.notes.length ? ` (${c.notes.join("; ")})` : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </section>

      <ErrorNote error={problems.length ? `Fix before running: ${problems.join("; ")}.` : error} />
      <div className="row">
        <button className="btn primary" onClick={onRun} disabled={running || problems.length > 0 || settings.milestones.length === 0}>
          {running ? "Checking..." : "Check my deck"}
        </button>
        <span className="muted">
          Runs your list plus a few what-if variants over the same shuffles; usually 5 to 30 seconds.
          {settings.goal !== "assess" && " The advice also measures cards one at a time, so allow up to a couple of minutes."}
        </span>
      </div>
    </div>
  );
}
