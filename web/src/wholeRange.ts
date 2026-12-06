// Whole numbers, or ranges of them, as players type them: "5", "4-6" or "4 to 6".
// The server reads them the same way (src/goldfish/config/whole_range.py).

const RANGE_RE = /^\s*(\d+)\s*(?:(?:-|to)\s*(\d+)\s*)?$/;

/** [low, high] (equal for one number), null when blank, or "bad" for anything else. */
export function parseWholeRange(text: string): [number, number] | null | "bad" {
  if (text.trim() === "") return null;
  const m = RANGE_RE.exec(text);
  if (!m) return "bad";
  const lo = Number(m[1]);
  const hi = m[2] === undefined ? lo : Number(m[2]);
  return hi < lo ? "bad" : [lo, hi];
}

/** "5" or "4-6"; "" when there is no number. */
export function formatWholeRange(lo: number | null | undefined, hi: number | null | undefined): string {
  if (hi === null || hi === undefined) return "";
  return lo !== null && lo !== undefined && lo !== hi ? `${lo}-${hi}` : String(hi);
}

/** "T5" or "T4 to T6", as the report writes a target. */
export function targetText(from: number | null | undefined, by: number | null): string {
  if (by === null) return "";
  return from ? `T${from} to T${by}` : `T${by}`;
}
