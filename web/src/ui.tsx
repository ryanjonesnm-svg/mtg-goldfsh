import { useState, type ReactNode } from "react";
import type { Job, Severity } from "./types";

const ICON: Record<Severity, string> = { problem: "✕", warning: "!", info: "i", ok: "✓" };
const LABEL: Record<Severity, string> = { problem: "Problem", warning: "Warning", info: "Info", ok: "OK" };

/** Status is never colour alone: icon plus label, label in text ink. */
export function Badge({ severity, label }: { severity: Severity; label?: string }) {
  return (
    <span className={`badge ${severity}`}>
      <span className="icon" aria-hidden="true">{ICON[severity]}</span>
      {label ?? LABEL[severity]}
    </span>
  );
}

export function TrackBadge({ onTrack }: { onTrack: boolean | null }) {
  if (onTrack === null) return <Badge severity="info" label="No target" />;
  return onTrack ? <Badge severity="ok" label="On track" /> : <Badge severity="problem" label="Off track" />;
}

/** A chart with a "show as table" switch (the table view is the accessible alternative). */
export function ChartOrTable({ chart, table, title }: { chart: ReactNode; table: ReactNode; title: string }) {
  const [asTable, setAsTable] = useState(false);
  return (
    <div>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <h3 style={{ margin: 0 }}>{title}</h3>
        <button className="linkish" onClick={() => setAsTable(!asTable)} aria-pressed={asTable}>
          {asTable ? "Show chart" : "Show as table"}
        </button>
      </div>
      {asTable ? <div className="table-wrap">{table}</div> : chart}
    </div>
  );
}

export function Progress({ job, label }: { job: Job<unknown> | null; label: string }) {
  if (!job) return null;
  const pct = job.total > 0 ? Math.round((100 * job.done) / job.total) : 0;
  return (
    <div className="stack" aria-live="polite">
      <div className="muted">
        {label}: {job.phase || "waiting"}
        {job.total > 1 ? ` (${job.done.toLocaleString()} of ${job.total.toLocaleString()} games)` : ""}
      </div>
      <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}>
        <div style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function ErrorNote({ error }: { error: string | null }) {
  if (!error) return null;
  return <div className="notice error" role="alert">{error}</div>;
}

export function pct(v: number | null | undefined, digits = 1): string {
  return v === null || v === undefined ? "n/a" : `${v.toFixed(digits)}%`;
}

export function signed(v: number, digits = 1): string {
  return `${v > 0 ? "+" : v < 0 ? "-" : "±"}${Math.abs(v).toFixed(digits)}`;
}

export const ROLE_LABEL: Record<string, string> = {
  land: "land",
  mdfc_land: "modal double faced land",
  mana_rock: "mana rock",
  mana_dork: "mana dork",
  land_ramp: "land ramp",
  ramp: "other ramp",
  ritual: "ritual",
  card_draw: "card draw",
  tutor: "tutor",
  removal: "removal / interaction",
  threat: "threat",
  payoff: "payoff",
  other: "other",
  uncastable: "uncastable",
  unmatched: "unmatched",
};
