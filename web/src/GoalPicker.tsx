import type { Goal } from "./types";

export const GOALS: { id: Goal; label: string; help: string }[] = [
  {
    id: "assess",
    label: "Where my deck is at",
    help: "The bracket it plays like, how fast it wins against each bracket's turns, how consistent it is, and what holds it back.",
  },
  {
    id: "lower",
    label: "How to lower its power level",
    help: "What to cut to bring it down to a bracket: first what the bracket rules require, then the cards measured to speed it up most, played together to check the result.",
  },
  {
    id: "consistency",
    label: "How to make it more consistent",
    help: "What makes it hit your milestones by their target turns in more games, within your bracket: land, colour and card draw changes that test well, and cards that do nothing measurable, tried as ramp and as card draw.",
  },
  {
    id: "power",
    label: "How to raise its power level",
    help: "What makes it win sooner, within your bracket or up to the one you aim for: the deck check's changes that bring the win sooner, cards that do nothing measurable, and the Game Changers and combos the bracket still allows.",
  },
];

const AIM_WORDS: Record<Exclude<Goal, "assess">, { label: string; auto: string }> = {
  lower: { label: "Bring it down to", auto: "Pick for me: the bracket I picked if it plays above it, else one below where it plays" },
  consistency: { label: "Stay within", auto: "Pick for me: the bracket I picked, else the one it plays like" },
  power: { label: "Stay within, or go up to", auto: "Pick for me: the bracket I picked, else the one it plays like" },
};

export const GOAL_LABEL: Record<Goal, string> = Object.fromEntries(GOALS.map((g) => [g.id, g.label])) as Record<Goal, string>;

/** The question asked before the check runs: what the player wants to find out (required), and for every goal but assess, the bracket to aim for. */
export function GoalPicker({ choice, onPick, aim, onAim, names }: {
  choice: Goal | "";
  onPick: (g: Goal) => void;
  aim: number | null;
  onAim: (b: number | null) => void;
  names: Record<string, string>;
}) {
  return (
    <fieldset className="goal-pick">
      <legend>What do you want to find out? (required)</legend>
      {GOALS.map((g) => (
        <label key={g.id} className="radio">
          <input type="radio" name="goal" value={g.id} checked={choice === g.id} onChange={() => onPick(g.id)} />
          <span>
            <strong>{g.label}</strong>
            <span className="muted"> {g.help}</span>
          </span>
        </label>
      ))}
      {choice !== "" && choice !== "assess" && (
        <label style={{ marginTop: "0.4rem" }}>
          {AIM_WORDS[choice].label}
          <select value={aim ?? ""} onChange={(e) => onAim(e.target.value === "" ? null : Number(e.target.value))}>
            <option value="">{AIM_WORDS[choice].auto}</option>
            {Object.entries(names).map(([b, name]) => <option key={b} value={b}>Bracket {b}: {name}</option>)}
          </select>
        </label>
      )}
    </fieldset>
  );
}
