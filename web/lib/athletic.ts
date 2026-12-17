// Recognising an Athletic.net season page (the same rules as server/coach_api/athletic.py).

const TITLE = /\b((?:19|20)\d\d)\s+(outdoor|indoor|cross country|xc)?\s*event progress/i;
export const PASTE_KEY = "athleticSeasonPaste";

export function looksLikeSeasonPage(text: string): boolean {
  const head = text.slice(0, 5000);
  return TITLE.test(head) || /age\s+gr\s+athlete\s+pb\s+sb/i.test(head);
}

/** The season named in the page title, as the "kind:year" value the season picker uses. */
export function detectSeason(text: string): string | null {
  const m = TITLE.exec(text.slice(0, 5000));
  if (!m) return null;
  const y = Number(m[1]);
  const word = (m[2] ?? "outdoor").toLowerCase();
  const kind = word === "xc" || word === "cross country" ? "xc" : word;
  return `${kind}:${kind === "xc" ? y : y - 1}`;
}
