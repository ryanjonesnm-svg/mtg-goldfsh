import type { CompareResult, DeckIn, DeckSummary, Imported, Job, PasteNeeded, Report, SettingsIn, SiteRow, Status } from "./types";

export class ApiError extends Error {}

async function call<T>(path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Cannot reach the goldfish server. Is `goldfish serve` still running?");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data?.detail;
    if (typeof detail === "string") throw new ApiError(detail);
    if (Array.isArray(detail)) throw new ApiError(detail.map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc ?? []).slice(1).join(".")}: ${d.msg}`).join("; "));
    throw new ApiError(`The server answered ${res.status}.`);
  }
  return data as T;
}

export const api = {
  status: () => call<Status>("/api/status"),
  sites: () => call<SiteRow[]>("/api/sites"),
  importUrl: (url: string) => call<Imported | PasteNeeded>("/api/import", { url }),
  loadDeck: (deck: DeckIn) => call<DeckSummary>("/api/deck", deck),
  startCheck: (deck: DeckIn, settings: SettingsIn) => call<Job<Report>>("/api/check", { deck, settings }),
  startCompare: (a: DeckIn, b: DeckIn, settings: SettingsIn) => call<Job<CompareResult>>("/api/compare", { deck_a: a, deck_b: b, settings }),
  /** Downloads the Scryfall card data and then the Commander Spellbook combo data. */
  refreshData: () => call<Job<unknown>>("/api/cards/refresh", {}),
  job: <T>(id: string) => call<Job<T>>(`/api/jobs/${id}`),
};

/** Poll a job until it finishes, reporting progress. Resolves with the result or rejects with the job's error. */
export async function waitFor<T>(job: Job<T>, onProgress: (j: Job<T>) => void, signal?: AbortSignal): Promise<T> {
  let current = job;
  while (current.state === "queued" || current.state === "running") {
    onProgress(current);
    await new Promise((r) => setTimeout(r, 350));
    if (signal?.aborted) throw new ApiError("cancelled");
    current = await api.job<T>(current.id);
  }
  if (current.state === "error") throw new ApiError(current.error ?? "the job failed");
  onProgress(current);
  return current.result as T;
}

export function looksLikeUrl(text: string): boolean {
  const t = text.trim();
  return !t.includes("\n") && /^(https?:\/\/)?([\w-]+\.)+[a-z]{2,}(\/\S*)?$/i.test(t);
}
