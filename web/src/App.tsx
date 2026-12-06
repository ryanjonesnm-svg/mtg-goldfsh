import { useEffect, useState } from "react";
import { api, ApiError, waitFor } from "./api";
import { ComparePanel } from "./ComparePanel";
import { DataNotice, dataDate } from "./DataStatus";
import { DeckStep } from "./DeckStep";
import { ReportView } from "./ReportView";
import { StrategyStep } from "./StrategyStep";
import type { DeckIn, DeckSummary, Goal, Job, Report, SettingsIn, Status } from "./types";
import { ErrorNote, Progress } from "./ui";

type Step = "deck" | "strategy" | "report" | "compare";
type Theme = "auto" | "light" | "dark";

const EMPTY_DECK: DeckIn = { text: "", name: "", commanders: [], role_overrides: {} };
const DEFAULT_SETTINGS: SettingsIn = {
  iterations: 10000,
  horizon: 12,
  game: "multiplayer",
  on_the_play: true,
  seed: null,
  bracket: null,
  on_track_pct: null,
  land_range: null,
  goal: "assess",
  goal_bracket: null,
  milestones: [],
};

export function App() {
  const [status, setStatus] = useState<Status | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [step, setStep] = useState<Step>("deck");
  const [deckIn, setDeckIn] = useState<DeckIn>(EMPTY_DECK);
  const [deck, setDeck] = useState<DeckSummary | null>(null);
  const [settings, setSettings] = useState<SettingsIn>(DEFAULT_SETTINGS);
  // The bracket is required before the strategy step: "1" to "5", or "unsure". "" means not picked yet.
  const [bracketChoice, setBracketChoice] = useState("");
  // What the player wants to find out is also required before the strategy step. "" means not picked yet.
  const [goalChoice, setGoalChoice] = useState<Goal | "">("");
  const [report, setReport] = useState<Report | null>(null);
  const [job, setJob] = useState<Job<unknown> | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [theme, setTheme] = useState<Theme>(() => (localStorage.getItem("goldfish-theme") as Theme) || "auto");

  useEffect(() => {
    if (theme === "auto") delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = theme;
    localStorage.setItem("goldfish-theme", theme);
  }, [theme]);

  useEffect(() => {
    let stop = false;
    const poll = async () => {
      try {
        const s = await api.status();
        if (stop) return;
        setStatus(s);
        setStatusError(null);
        const busy = (x: string) => x === "loading" || x === "refreshing";
        if (busy(s.cards) || busy(s.combos)) setTimeout(poll, 1500);
        else if (s.cards_retrying || s.combos_retrying) setTimeout(poll, 15000); // a download failed and the server retries it
      } catch (e) {
        if (stop) return;
        setStatusError(e instanceof ApiError ? e.message : String(e));
        setTimeout(poll, 3000);
      }
    };
    poll();
    return () => { stop = true; };
  }, []);

  const loadDeck = async (next: DeckIn) => {
    const summary = await api.loadDeck(next);
    const isNewDeck = !deck || deck.name !== summary.name || deck.commanders.join("|") !== summary.commanders.join("|");
    setDeckIn({ ...next, name: summary.name, commanders: summary.commanders });
    setDeck(summary);
    if (isNewDeck || settings.milestones.length === 0) {
      setSettings((s) => ({ ...s, milestones: summary.default_milestones }));
    }
    if (isNewDeck) pickBracket("");
    setReport(null);
  };

  const pickBracket = (choice: string) => {
    setBracketChoice(choice);
    // a new bracket brings its own bar, so a bar set by hand is dropped
    setSettings((s) => ({ ...s, bracket: choice === "" || choice === "unsure" ? null : Number(choice), on_track_pct: null }));
  };

  const pickGoal = (goal: Goal) => {
    setGoalChoice(goal);
    setSettings((s) => ({ ...s, goal, goal_bracket: goal === "assess" ? null : s.goal_bracket }));
  };
  const aimBracket = (goal_bracket: number | null) => setSettings((s) => ({ ...s, goal_bracket }));

  // The deck's bracket hints include two-card combos only once the combo data
  // has loaded; fetch them again when it arrives.
  const combosState = status?.combos;
  useEffect(() => {
    if (combosState !== "ready" || !deck || deck.bracket_hints.combos_checked) return;
    api.loadDeck(deckIn).then(setDeck).catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [combosState, deck?.name]);

  const override = async (card: string, role: string) => {
    const role_overrides = { ...deckIn.role_overrides };
    if (role) role_overrides[card] = role;
    else delete role_overrides[card];
    const next = { ...deckIn, role_overrides };
    try {
      const summary = await api.loadDeck(next);
      setDeckIn(next);
      setDeck(summary);
      setRunError(null);
    } catch (e) {
      setRunError(e instanceof ApiError ? e.message : String(e));
    }
  };

  const run = async () => {
    setRunError(null);
    try {
      const started = await api.startCheck(deckIn, settings);
      setJob(started);
      const result = await waitFor(started, setJob);
      setReport(result as Report);
      setStep("report");
      window.scrollTo({ top: 0 });
    } catch (e) {
      setRunError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setJob(null);
    }
  };

  // Downloads both the card and the combo data now (also the retry after a failure).
  const refreshData = async () => {
    try {
      const started = await api.refreshData();
      setStatus((s) => (s ? { ...s, cards: s.card_count > 0 ? "refreshing" : "loading" } : s));
      await waitFor(started, () => undefined);
    } catch (e) {
      setStatusError(e instanceof ApiError ? e.message : String(e));
    }
    try {
      setStatus(await api.status());
    } catch {
      // the status poll reports a server that cannot be reached
    }
  };

  const cardsReady = status?.cards === "ready" || (status?.cards === "refreshing" && status.card_count > 0);
  const steps: { id: Step; label: string; enabled: boolean }[] = [
    { id: "deck", label: "1. Deck", enabled: true },
    { id: "strategy", label: "2. Strategy", enabled: !!deck && bracketChoice !== "" && goalChoice !== "" },
    { id: "report", label: "3. Report", enabled: !!report },
    { id: "compare", label: "Compare", enabled: !!deck },
  ];

  return (
    <div className="app">
      <header className="topbar">
        <span className="brand">Goldfish</span>
        <span className="muted">Is your Commander deck on track?</span>
        <nav className="steps" aria-label="Steps">
          {steps.map((s) => (
            <button key={s.id} disabled={!s.enabled} aria-current={step === s.id ? "step" : undefined} onClick={() => setStep(s.id)}>{s.label}</button>
          ))}
        </nav>
        <span className="spacer" />
        <label style={{ flexDirection: "row", alignItems: "center", gap: "0.4rem" }}>
          Theme
          <select value={theme} onChange={(e) => setTheme(e.target.value as Theme)}>
            <option value="auto">System</option>
            <option value="light">Light</option>
            <option value="dark">Dark</option>
          </select>
        </label>
      </header>

      {statusError && <ErrorNote error={statusError} />}
      {status && <DataNotice status={status} onRetry={refreshData} />}

      {step === "deck" && (
        <DeckStep deckIn={deckIn} deck={deck} cardsReady={cardsReady} onLoad={loadDeck} onNext={() => setStep("strategy")}
          status={status} bracketChoice={bracketChoice} onPickBracket={pickBracket}
          goalChoice={goalChoice} onPickGoal={pickGoal} aimBracket={settings.goal_bracket} onAimBracket={aimBracket} />
      )}
      {step === "strategy" && deck && status && (
        <>
          <StrategyStep deck={deck} deckIn={deckIn} settings={settings} setSettings={setSettings} onOverride={override} onRun={run} running={job !== null} error={runError}
            brackets={status.brackets} bracketNames={status.bracket_names} onChangeBracket={() => setStep("deck")} />
          <div style={{ marginTop: "1rem" }}><Progress job={job} label="Checking" /></div>
        </>
      )}
      {step === "report" && report && <ReportView report={report} onEdit={() => setStep("strategy")} />}
      {step === "compare" && deck && <ComparePanel deckA={deckIn} settings={settings} />}

      <footer className="footer">
        <p>{status?.credit ?? "Card data from Scryfall (scryfall.com). Not produced by or endorsed by Scryfall or Wizards of the Coast."}</p>
        <p>{status?.combos_credit ?? "Combo data from Commander Spellbook (commanderspellbook.com). Not produced by or endorsed by Commander Spellbook."}</p>
        <p>
          mtg-goldfish {status?.version ?? ""}
          {status && status.card_count > 0 && ` | ${status.card_count.toLocaleString()} cards${dataDate(status.cards_loaded_at)}`}
          {status && status.combo_count > 0 && ` | ${status.combo_count.toLocaleString()} two-card combos${dataDate(status.combos_loaded_at)}`}
          {status && status.combos === "loading" && " | loading combo data"}
          {status && !status.offline && (
            <> | <button className="linkish" onClick={refreshData} disabled={status.cards === "loading" || status.cards === "refreshing"}>update card and combo data</button></>
          )}
        </p>
      </footer>
    </div>
  );
}
