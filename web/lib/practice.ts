// Reading what a coach types when logging a practice: the workout ("3x300"), rep times typed without
// punctuation ("382"), and lists of names and times pasted from notes or a spreadsheet.

import type { WorkoutRules } from "./api";

// ---- the workout ---------------------------------------------------------------

export const MAX_REPS = 30;

/** "3x300", "300 200 150", "2x300 + 2x150" or "2x(300, 200)" -> one distance in metres per rep. */
export function readPlan(text: string): number[] {
  const t = text.toLowerCase().replace(/×|\*/g, "x").replace(/(\d),(?=\d{3}\b)/g, "$1 ")
    .replace(/\b(\d+)\s*x\s*(\d+)\s*x\s*/g, (_, a, b) => `${a * b}x`);
  const out: number[] = [];
  const list = (s: string) => {
    const found: number[] = [];
    // A number right after "@" or before a unit of time or a percent is a pace, rest or effort, not a distance.
    const re = /(@\s*)?(?<![\d.:])(?:(\d+)\s*x\s*)?(\d+(?:\.\d+)?|(?=mile))\s*(miles?|km?|m)?(?![\d.:a-z])(?!\s*(?:%|'|"|sec|min|s\b|hours?\b|hr))/g;
    for (const m of s.matchAll(re)) {
      if (m[1]) continue;
      const unit = m[4] ?? "";
      const metres = unit.startsWith("mile") ? (Number(m[3]) || 1) * 1609 : unit.startsWith("k") ? Number(m[3]) * 1000 : Number(m[3]);
      if (metres < 20 || metres > 20000) continue;
      for (let i = 0; i < Math.min(Number(m[2] ?? 1), MAX_REPS); i++) found.push(Math.round(metres));
    }
    return found;
  };
  let rest = 0;
  for (const m of t.matchAll(/(\d+)\s*x\s*\(([^)]*)\)/g)) {
    out.push(...list(t.slice(rest, m.index)));
    const inner = list(m[2]);
    for (let i = 0; i < Math.min(Number(m[1]), MAX_REPS); i++) out.push(...inner);
    rest = m.index + m[0].length;
  }
  out.push(...list(t.slice(rest)));
  return out.slice(0, MAX_REPS);
}

export const isFlying = (plan: string) => /\bfl(y|ys|ies|ying)\b/i.test(plan);

/** The workout type that fits, so the coach only opens the list when it's wrong. */
export function guessType(plan: string, distances: number[], endurance: boolean): string {
  if (/tempo/i.test(plan) || !distances.length) return /tempo/i.test(plan) ? "Tempo" : "Other";
  const d = Math.max(...distances);
  if (isFlying(plan) && d === 30) return "Flying 30 test";
  if (/time trial|\btt\b/i.test(plan)) return d === 150 ? "150 time trial" : d === 300 ? "300 time trial" : "Other time trial";
  if (d < 100) return "Acceleration / speed";
  if (d < 150) return "Speed endurance";
  if (d <= 300 && !endurance) return "Special endurance";
  if (d === 300 || d === 400 || d === 600) return "Goal-pace reps (300/400/600)";
  if (d === 800) return "Repeat 800s";
  if (d === 1000) return "1000m rep or time trial";
  return "Distance intervals";
}

/** What a workout does once it's saved. The rules come from the server (WORKOUT_RULES in predictions.py). */
export function countsToward(rules: WorkoutRules, w: { type: string; distances: number[]; flying: boolean; effort: number | null; date: string },
  today: string): string {
  const type = w.type.trim().toLowerCase();
  const all = [...new Set(w.distances)];
  const fly = all.filter((d) => d === 30 && type.includes("fly"));
  const reps = all.filter((d) => rules.distances.includes(d) && rules.rep_types.includes(type) && !w.flying);
  const easy = w.effort !== null && w.effort <= rules.no_trust_effort;
  const counts = all.filter((d) => fly.includes(d) || (reps.includes(d) && !easy));
  if (counts.length && (Date.parse(today) - Date.parse(w.date)) / 86_400_000 > rules.days) {
    return `Saved to history only. It's more than ${rules.days / 7} weeks old, too long ago to change today's predictions.`;
  }
  if (!counts.length) {
    return reps.length ? `Saved to history only. Reps at ${rules.no_trust_effort}% effort or easier don't change predictions.`
      : "Saved to history only. It won't change a prediction.";
  }
  if (counts.length === all.length) return "Counts toward sprint predictions.";
  return `The ${counts.map((d) => `${d}s`).join(" and ")} count toward sprint predictions. The rest is saved to history only.`;
}

// ---- times ---------------------------------------------------------------------

// Faster than anyone runs each distance (seconds). Up to four times as long still counts as a rep.
const FASTEST: [number, number][] = [[20, 1.6], [30, 2.4], [60, 5.8], [100, 9.3], [150, 14], [200, 18.8], [300, 29.5], [400, 42],
  [600, 70], [800, 98], [1000, 128], [1609, 220], [3200, 465], [5000, 745], [10000, 1550], [20000, 3300]];
const SLOWEST = 4;

function fastest(distance: number): number {
  const i = Math.min(Math.max(FASTEST.findIndex(([d]) => d >= distance), 1), FASTEST.length - 1);
  const [d0, t0] = FASTEST[i - 1], [d1, t1] = FASTEST[i];
  return t0 * (distance / d0) ** (Math.log(t1 / t0) / Math.log(d1 / d0));
}

export function plausible(seconds: number, distance: number): boolean {
  const best = fastest(distance);
  return seconds >= best && seconds <= best * SLOWEST;
}

/**
 * A rep time in seconds, or null if it can't be read. Punctuation is optional: for a 300, 382 is 38.2
 * and 1054 is 1:05.4; for an 800, 235 is 2:35. The distance says which reading makes sense.
 */
export function readTime(text: string, distance: number): number | null {
  const t = text.trim().replace(/,/g, ".");
  let m: RegExpMatchArray | null;
  if ((m = t.match(/^(\d+)[:.](\d{2})[:.](\d{1,2})$/)) && Number(m[2]) < 60) return Number(m[1]) * 60 + Number(`${m[2]}.${m[3]}`);
  if ((m = t.match(/^(\d+):(\d{2})$/)) && Number(m[2]) < 60) return Number(m[1]) * 60 + Number(m[2]);
  if ((m = t.match(/^(\d*)\.(\d+)$/)) && Number(t) > 0) {
    const clock = m[2].length === 2 && Number(m[2]) < 60 ? Number(m[1]) * 60 + Number(m[2]) : null; // 1.12 for a 400
    return clock !== null && !plausible(Number(t), distance) && plausible(clock, distance) ? clock : Number(t);
  }
  if (!/^\d{1,6}$/.test(t)) return null;
  const tries: number[] = [];
  const clock = (min: string, sec: string, part = "") => {
    if (min && sec.length === 2 && Number(sec) < 60) tries.push(Number(min) * 60 + Number(`${sec}.${part || 0}`));
  };
  const n = t.length;
  tries.push(...(n === 2 ? [Number(t), Number(t) / 10] : n === 3 ? [Number(t) / 10, Number(t) / 100] : n === 4 ? [Number(t) / 100] : []));
  clock(t.slice(0, -2), t.slice(-2));
  clock(t.slice(0, -3), t.slice(-3, -1), t.slice(-1));
  clock(t.slice(0, -4), t.slice(-4, -2), t.slice(-2));
  tries.push(Number(t));
  return tries.find((s) => plausible(s, distance)) ?? null;
}

/** 38.2, 1:05.4, 2:35: only the digits that were typed. */
export function showTime(seconds: number): string {
  const hundredths = Math.round(seconds * 100);
  const min = Math.floor(hundredths / 6000);
  const rest = (hundredths - min * 6000) / 100;
  if (!min) return Number.isInteger(rest) ? rest.toFixed(1) : String(rest);
  const [whole, part] = String(rest).split(".");
  return `${min}:${whole.padStart(2, "0")}${part ? `.${part}` : ""}`;
}

// ---- pasted lists ----------------------------------------------------------------

export type Named = { id: number; first_name: string; last_name: string };
export type PastedLine = { line: string; times: string[]; ids: number[] };

const words = (s: string) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/['’.]/g, "")
  .split(/[^a-z]+/).filter((w) => w && !/^(dnf|dns|x)$/.test(w));

/** Everyone the name could be. Tries the full name, then an initial, then one name, then a short form. */
function whoIs(name: string[], athletes: Named[]): number[] {
  if (!name.length) return [];
  const key = [...name].sort().join(" ");
  const tests: ((f: string[], l: string[]) => boolean)[] = [
    (f, l) => [...f, ...l].sort().join(" ") === key,
    (f, l) => name.length > 1 && l.length > 0 && l.every((w) => name.includes(w)) && name.some((w) => !l.includes(w) && !!f[0]?.startsWith(w)),
    (f, l) => name.length === 2 && f.includes(name[0]) && !!l[0]?.startsWith(name[1]),
    (f, l) => l.join(" ") === name.join(" ") || f.join(" ") === name.join(" "),
    (f) => name.length === 1 && name[0].length >= 3 && !!f[0]?.startsWith(name[0]),
  ];
  for (const test of tests) {
    const hits = athletes.filter((a) => test(words(a.first_name), words(a.last_name)));
    if (hits.length) return hits.map((a) => a.id);
  }
  return [];
}

/**
 * Lines like "Smith 38.2 38.9", "Jane Smith: 38.2, 38.9" or cells copied from a spreadsheet.
 * A line that names nobody but reads as a workout ("3x300") comes back as the plan.
 */
export function readPaste(text: string, athletes: Named[], picked: number[]): { plan: string | null; lines: PastedLine[] } {
  let plan: string | null = null;
  const lines: PastedLine[] = [];
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim().replace(/^(?:[-•*]|\d+[.)])\s+/, "");
    if (!line) continue;
    if (/\d\s*[x×]\s*\(?\d/i.test(line)) { if (readPlan(line).length) plan ??= line; continue; }
    // Digits touching a letter belong to a word, not a time.
    const times = line.match(/(?<![\w.:])\d+(?:[:.]\d+)*(?![\w:])/g) ?? [];
    const name = words(line);
    if (!name.length && !times.length) continue;
    let ids = whoIs(name, athletes);
    const ran = ids.filter((id) => picked.includes(id));
    if (ids.length > 1 && ran.length === 1) ids = ran; // two Smiths, one of them at practice
    if (!ids.length && !times.length) continue; // a heading
    lines.push({ line, times, ids });
  }
  return { plan, lines };
}
