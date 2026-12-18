// Recognising an Athletic.net season page (the same rules as server/coach_api/athletic.py).

const TITLE = /\b((?:19|20)\d\d)\s+(outdoor|indoor|cross country|xc)?\s*event progress/i;
export const PASTE_KEY = "athleticSeasonPaste";

const GRID = /^\s*((?:19|20)\d\d)\s+(?:outdoor\s+|cross country\s+|xc\s+)?results grid\s*$/im;
const BESTS = /\b((?:19|20)\d\d)\s+season bests/i;
const DISTANCE = /^\s*([\d.,]+)\s*(miles?|meters?|k|km)\s*\|?\s*$/i;
const SEX = /^\s*(mens|womens|boys|girls)\s*$/i;

/** A Season Bests paste: a distance heading followed by a Mens/Womens block (title optional). */
function looksLikeBests(text: string): boolean {
  const lines = text.slice(0, 20000).split(/\r?\n/).filter((l) => l.trim());
  return lines.some((l, i) => DISTANCE.test(l) && lines.slice(i + 1, i + 4).some((x) => SEX.test(x)));
}

/** Every distance heading is a cross country distance (3000m and up, or 2+ miles). */
function xcDistancesOnly(text: string): boolean {
  const ds = text.split(/\r?\n/).map((l) => DISTANCE.exec(l)).filter(Boolean) as RegExpExecArray[];
  return ds.length > 0 && ds.every((m) => {
    const x = Number(m[1].replace(/,/g, ""));
    const u = m[2].toLowerCase();
    return u.startsWith("mile") ? x >= 2 : (u.startsWith("k") ? x * 1000 : x) >= 3000;
  });
}

export function looksLikeSeasonPage(text: string): boolean {
  const head = text.slice(0, 5000);
  return TITLE.test(head) || /age\s+gr\s+athlete\s+pb\s+sb/i.test(head) || GRID.test(text.slice(0, 20000))
    || looksLikeBests(text);
}

/** The season named in the page title, as the "kind:year" value the season picker uses. */
export function detectSeason(text: string): string | null {
  const m = TITLE.exec(text.slice(0, 5000));
  if (!m) {
    const g = GRID.exec(text.slice(0, 20000));
    if (g) return `xc:${g[1]}`;
    if (looksLikeBests(text) && xcDistancesOnly(text)) {
      const b = BESTS.exec(text.slice(0, 5000));
      return b ? `xc:${b[1]}` : "xc:latest";  // no title: the most recent cross country season
    }
    return null;
  }
  const y = Number(m[1]);
  const word = (m[2] ?? "outdoor").toLowerCase();
  const kind = word === "xc" || word === "cross country" ? "xc" : word;
  return `${kind}:${kind === "xc" ? y : y - 1}`;
}
