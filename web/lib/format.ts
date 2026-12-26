export function fmtTime(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || Number.isNaN(seconds)) return "";
  if (seconds < 60) return seconds.toFixed(2);
  const m = Math.floor(seconds / 60);
  const s = seconds - m * 60;
  if (m < 60) return `${m}:${s.toFixed(2).padStart(5, "0")}`;
  const h = Math.floor(m / 60);
  return `${h}:${String(m % 60).padStart(2, "0")}:${s.toFixed(2).padStart(5, "0")}`;
}

/** A time that is only a rough estimate, without decimals it hasn't earned: "58.4", "6:16". */
export function fmtRough(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "";
  return seconds < 59.95 ? seconds.toFixed(1) : fmtTime(Math.round(seconds)).replace(/\.00$/, "");
}

/** An athlete's page, on the Progress tab for one event: where a list about that event should lead. */
export const progressLink = (athleteId: number, event: string) =>
  `/athletes/${athleteId}?tab=progress&event=${encodeURIComponent(event)}`;

// "52.31", "1:04.18", "4:32.1" -> seconds. Returns null if it doesn't parse.
export function parseTime(text: string): number | null {
  const t = text.trim();
  const m = t.match(/^(?:(\d+):)?(?:(\d+):)?(\d+(?:\.\d+)?)$/);
  if (!m) return null;
  const [, a, b, c] = m;
  let h = 0, min = 0;
  if (b !== undefined) { h = Number(a); min = Number(b); }
  else if (a !== undefined) { min = Number(a); }
  const v = h * 3600 + min * 60 + Number(c);
  return v > 0 ? v : null;
}

export const EVENT_NAMES: Record<string, string> = {
  "100m": "100m", "200m": "200m", "400m": "400m", "800m": "800m", "1600m": "1600m",
  "mile": "Mile", "2mile": "2 Mile",
};

export function eventName(code: string): string {
  if (code.startsWith("xc:")) {
    const d = code.slice(3);
    return `${EVENT_NAMES[d] ?? d.replace(/000m$/, "K").replace(/mile$/, " Mile")} XC`;
  }
  return EVENT_NAMES[code] ?? code.replace(/mH$/, "m Hurdles").replace(/mSC$/, "m Steeple");
}

/** The events Gressen predicts, shortest first. */
export const PREDICTED_EVENTS = ["100m", "200m", "400m", "800m", "1600m"];

/** "a", "a or b", "a, b or c". */
export const listOf = (items: string[], word = "or") =>
  items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} ${word} ${items[items.length - 1]}`;

export const sexLabel = (s: string) => (s === "F" ? "Girls" : "Boys");

// The demo team is set on its own day (Shell sets it), so forms there start from that day too.
let demoDay: string | null = null;
export const setDemoDay = (iso: string | null) => { demoDay = iso; };

export function today(): string {
  if (demoDay) return demoDay;
  const d = new Date();
  const off = d.getTimezoneOffset();
  return new Date(d.getTime() - off * 60000).toISOString().slice(0, 10);
}

// "2026-12-16" -> "12/16/26"
export function shortDate(iso: string): string {
  const [y, m, d] = iso.split("-");
  return `${Number(m)}/${Number(d)}/${y.slice(2)}`;
}

// "2026-12-05" -> "12/5/2026" (matches the date pickers)
export function usDate(iso: string): string {
  const [y, m, d] = iso.split("-");
  return `${Number(m)}/${Number(d)}/${y}`;
}

// "2026-03-14" or an ISO timestamp -> "Mar 14, 2026"
export function longDate(iso: string): string {
  if (iso.length > 10) return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${months[m - 1]} ${d}, ${y}`;
}

/**
 * The season a date falls in: Aug 1 - Dec 9 cross country, Dec 10 - Feb indoor, Mar - Jul outdoor.
 * Same dates as the server's automatic season (server/coach_api/seasons.py, kind_by_date).
 */
export function venueForDate(iso: string): "xc" | "indoor" | "outdoor" {
  const [, m, d] = iso.split("-").map(Number);
  if ((m >= 8 && m <= 11) || (m === 12 && d < 10)) return "xc";
  return m === 12 || m <= 2 ? "indoor" : "outdoor";
}

/** Class for a race time: red when the tailwind was over the legal +2.0 m/s. */
export const windClass = (wind: number | null | undefined) => (wind != null && wind > 2 ? "wind-aided" : undefined);

/** Events short enough for wind to be recorded. */
export const WIND_EVENTS = ["55m", "60m", "100m", "200m", "100mH", "110mH"];

/** A difference in seconds as words: -1.26 -> "1.26 faster". Negative is always faster. */
export function timeDiff(seconds: number): string {
  const v = fmtTime(Math.abs(seconds));
  return Number(Math.abs(seconds).toFixed(2)) === 0 ? "Same" : `${v} ${seconds < 0 ? "faster" : "slower"}`;
}

/** A percentage change in time as words, since a minus sign reads as a drop: -4.4 -> ["4.4%", "Faster"]. */
export function pctChange(p: number): [string, string] {
  return [`${Math.abs(p).toFixed(1)}%`, p < 0 ? "Faster" : p > 0 ? "Slower" : "Same"];
}
