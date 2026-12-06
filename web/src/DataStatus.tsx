// The card and combo data the server is using: still loading, an older copy in
// use because a download failed, or nothing at all. The server retries failed
// downloads by itself (after 1, 5, 15 and then every 60 minutes); the button
// asks it to try again now.
import type { Status } from "./types";

/** " (from 3 Dec)" for a load time in seconds since 1970, or "" when unknown. */
export function dataDate(loadedAt: number | null): string {
  if (!loadedAt) return "";
  return ` (from ${new Date(loadedAt * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short" })})`;
}

function retryNote(retrying: boolean): string {
  return retrying ? " The server tries again by itself." : "";
}

export function DataNotice({ status, onRetry }: { status: Status; onRetry: () => void }) {
  const lines: string[] = [];
  let canRetry = false;
  if (status.cards === "loading") {
    lines.push("Loading Scryfall card data. The first run downloads about 26 MB; after that the page starts in seconds.");
  } else if (status.cards === "error") {
    lines.push(`Card data could not be loaded: ${status.cards_error}.${retryNote(status.cards_retrying)}`);
    canRetry = true;
  } else if (status.cards_error) {
    lines.push(`Using the card data saved earlier${dataDate(status.cards_loaded_at)}: the update failed (${status.cards_error}).${retryNote(status.cards_retrying)}`);
    canRetry = true;
  }
  if (status.combos === "error") {
    lines.push(`Two-card combos cannot be checked: ${status.combos_error}.${retryNote(status.combos_retrying)}`);
    canRetry = true;
  } else if (status.combos === "ready" && status.combos_error) {
    lines.push(`Using the combo data saved earlier${dataDate(status.combos_loaded_at)}: the update failed (${status.combos_error}).${retryNote(status.combos_retrying)}`);
    canRetry = true;
  }
  if (!lines.length) return null;
  const busy = status.cards === "loading" || status.cards === "refreshing";
  return (
    <div className={`notice${status.cards === "error" ? " error" : ""}`} style={{ marginBottom: "1rem" }} role="status">
      {lines.map((l) => <div key={l}>{l}</div>)}
      {canRetry && !status.offline && (
        <button className="btn" style={{ marginTop: "0.4rem" }} onClick={onRetry} disabled={busy}>Try the download again now</button>
      )}
    </div>
  );
}
