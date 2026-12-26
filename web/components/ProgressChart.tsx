"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { api, Progress, ProgressEvent, ProgressPoint, ProgressSeason, RangePoint, TrendName } from "@/lib/api";
import { ComingBack, Early, standing } from "@/components/Trend";
import { eventName, fmtTime, pctChange, timeDiff, usDate, windClass } from "@/lib/format";

/*
 * Progress for one athlete and event, race by race.
 *
 * Each race gets its own evenly spaced slot (so a summer with no races takes no room),
 * grouped by season. In each slot: the app's range going into that race (shaded bar),
 * the app's prediction (short line) and the actual time (dot), joined by a thin line,
 * so prediction and result sit side by side. The last slot is Current Fitness today.
 * Faster is higher. The line between races is always the same grey: it can drop inside an improving
 * season, so a color on it would read wrong. The season's trend is a word under its name instead,
 * and green in the plot is only the PR.
 */

const KIND_WORD = { xc: "Cross Country", indoor: "Indoor", outdoor: "Outdoor" } as const;
const DAY = 86_400_000;
const daysBetween = (a: string, b: string) => Math.round((Date.parse(b) - Date.parse(a)) / DAY);

/** Axis label for a time: "52", "52.5", "2:10", with as many decimals as the tick step needs. */
function fmtTick(t: number, decimals: number) {
  if (t < 60) return t.toFixed(decimals);
  const m = Math.floor(t / 60);
  const s = (t - m * 60).toFixed(decimals);
  return `${m}:${s.padStart(decimals ? 3 + decimals : 2, "0")}`;
}

function niceStep(span: number, target: number) {
  const steps = [0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300];
  return steps.find((s) => span / s <= target) ?? 600;
}

function shortSeason(label: string) {
  return label.replace(/ Track$/, "").replace(" Cross Country", " XC");
}

/** "3/28" from "2026-03-28". */
function monthDay(iso: string) {
  const [, mo, d] = iso.split("-");
  return `${Number(mo)}/${Number(d)}`;
}

const TREND_WORD: Record<TrendName, string> = { improving: "Improving", flat: "Flat", declining: "Declining" };

const trendWord = (s: { trend: TrendName | null; early: boolean }) => (s.trend ? TREND_WORD[s.trend] + (s.early ? " (Early)" : "") : "");

/** The kind of season most of this event's races are in; season-to-season change compares those. */
function mainKind(ev: ProgressEvent): ProgressSeason["kind"] {
  const n: Record<string, number> = {};
  for (const s of ev.seasons) n[s.kind] = (n[s.kind] ?? 0) + ev.points.filter((p) => p.season_id === s.season_id).length;
  return (Object.entries(n).sort((a, b) => b[1] - a[1])[0]?.[0] ?? "outdoor") as ProgressSeason["kind"];
}

/** picked: the event a coach chose or came here for. One the athlete has no races in falls back to the first. */
export function ProgressPanel({ athleteId, version, picked, onPick }: {
  athleteId: number; version: number; picked: string | null; onPick: (event: string) => void;
}) {
  const [data, setData] = useState<Progress | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Progress>(`/athletes/${athleteId}/progress`).then(setData).catch((e) => setError(e.message));
  }, [athleteId, version]);

  if (error) return <div className="panel"><h2>Progress</h2><LoadError error={error} /></div>;
  if (!data) return null;
  const ev = data.events.find((e) => e.event === picked) ?? data.events[0] ?? null;

  return (
    <div className="panel progress">
      <div className="progress-head">
        <div>
          <h2>{ev ? `${eventName(ev.event)} Progress` : "Progress"}</h2>
          <p className="muted small">Each race next to its predicted time going in.</p>
        </div>
        {data.events.length > 0 && (
          <div className="table-scroll">
            <div className="tabs">
              {data.events.map((e) => (
                <button key={e.event} className={e === ev ? "active" : ""} onClick={() => onPick(e.event)}>
                  {eventName(e.event)}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
      {data.events.length === 0
        ? <p className="muted small">No races yet. Log or import races to see progress.</p>
        : ev && <EventProgress key={ev.event} ev={ev} today={data.today} />}
    </div>
  );
}

function EventProgress({ ev, today }: { ev: ProgressEvent; today: string }) {
  const best = ev.points.reduce((b, p) => (p.time < b.time ? p : b), ev.points[0]);
  const kind = mainKind(ev);
  const main = ev.seasons.filter((s) => s.kind === kind);
  const last = ev.points[ev.points.length - 1];
  const idle = daysBetween(last.date, today);
  const anyHand = ev.points.some((p) => p.hand_timed);

  return (
    <>
      <div className="progress-stats">
        <Stat label={`${eventName(ev.event)} PR`} value={fmtTime(best.time)} valueClass={windClass(best.wind)} sub={[`${usDate(best.date)}${best.estimated ? " est." : ""}`, best.meet].filter(Boolean).join(" · ")} />
        {main.length > 1 && (
          <Stat label={`${main[main.length - 1].best > main[0].best ? "Change" : "Improvement"} Since ${shortSeason(main[0].label)}`} value={timeDiff(main[main.length - 1].best - main[0].best)}
            sub={`${KIND_WORD[kind]} season best to season best`} />
        )}
        {ev.vs_app && (
          <Stat label="Faster Than Predicted" value={`${ev.vs_app.faster} of ${ev.vs_app.races} Races`}
            sub={`Average miss ${fmtTime(ev.vs_app.avg_miss)} · ${ev.vs_app.in_range} of ${ev.vs_app.races} in range`} />
        )}
      </div>

      <div className="chart-title">
        <h3>Race Times</h3>
        <span className="muted small">Faster is higher</span>
      </div>
      <RaceChart ev={ev} idle={idle} />

      {(anyHand || (ev.now && idle > 60)) && (
        <div className="progress-notes muted small">
          {ev.now && idle > 60 && (
            <p>Current Fitness is Gressen&apos;s prediction for racing the {eventName(ev.event)} today, {Math.round(idle / 30.4)} months after the last one, so it allows for time off. For next season, pick Next Season Potential on the Predictions tab.</p>
          )}
          {anyHand && <p>Hand times are plotted with the usual FAT adjustment added, so they line up with the predictions.</p>}
        </div>
      )}

      <div className="table-scroll"><table className="progress-table">
        <thead><tr><th>Season</th><th className="num">Season Best</th><th>Trend</th><th className="hide-mobile">vs. Before the Season</th>
          {ev.vs_app && <th className="num hide-mobile">Faster Than Predicted</th>}<th className="num hide-mobile">Races</th></tr></thead>
        <tbody>
          {[...ev.seasons].reverse().map((s) => (
            <tr key={s.season_id}>
              <td><span className="hide-mobile">{s.label}</span><span className="show-mobile-inline">{shortSeason(s.label)}</span></td>
              <td className={`num ${windClass(ev.points.find((p) => p.id === s.best_id)?.wind) ?? ""}`}>{fmtTime(s.best)}</td>
              <td className="nowrap">
                {s.trend ? <b className={`trend-text ${s.trend}`}>{TREND_WORD[s.trend]} {pctChange(s.trend_pct ?? 0).join(" ")}{s.early && <Early />}</b>
                  : <span className="muted">Too Few Races</span>}
                {s.coming_back && <div><ComingBack /></div>}
                {s.standing_pct !== null && <div className="muted small show-mobile">{standing(s.standing_pct, s.standing_from ?? "")}</div>}
              </td>
              <td className="nowrap muted hide-mobile">{s.standing_pct !== null && standing(s.standing_pct, s.standing_from ?? "")}</td>
              {ev.vs_app && <td className="num nowrap hide-mobile">{s.vs_app ? `${s.vs_app.faster} of ${s.vs_app.races}` : ""}</td>}
              <td className="num hide-mobile">{ev.points.filter((p) => p.season_id === s.season_id).length}</td>
            </tr>
          ))}
        </tbody>
      </table></div>
      <p className="muted small" style={{ margin: 0 }}>
        Trend is the best of the season&apos;s last three races against the best before those, so once an athlete has three races, one slow one doesn&apos;t change it.
        With two races, it&apos;s the second against the first, marked Early because it may well change with the next race.
        Someone slower whose latest race is the fastest of those three is trending back up, so they count as Flat.
        Ahead or Behind is the season best against the best time before that season, or the season&apos;s first race with nothing earlier.
      </p>
    </>
  );
}

/** The chart with its legend. idle: days since the last race. */
export function RaceChart({ ev, idle }: { ev: ProgressEvent; idle: number }) {
  return (
    <>
      <div className="chart-legend" aria-hidden>
        <span><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" className="pc-dot" /></svg>Actual Race Time</span>
        {ev.points.length > 1 && <span><svg width="16" height="16"><circle cx="8" cy="8" r="7.5" className="pc-pr-ring" /><circle cx="8" cy="8" r="4.5" className="pc-dot pr" /></svg>PR</span>}
        {(ev.vs_app !== null || ev.now !== null) && <>
          <span><svg width="16" height="12"><line x1="1" y1="6" x2="15" y2="6" className="pc-tick" /></svg>Predicted</span>
          <span><svg width="12" height="14"><rect x="2" y="1" width="8" height="12" className="pc-range" /></svg>Likely Range</span>
        </>}
      </div>

      <Chart ev={ev} idle={idle} />
    </>
  );
}

function Stat({ label, value, sub, valueClass = "" }: { label: string; value: string; sub?: string; valueClass?: string }) {
  return (
    <div className="stat-block">
      <div className="stat-label">{label}</div>
      <div className={`stat-value ${valueClass}`}>{value}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  );
}

type Slot = { kind: "race"; p: ProgressPoint; i: number } | { kind: "now"; r: RangePoint; i: number };

function Chart({ ev, idle }: { ev: ProgressEvent; idle: number }) {
  const outer = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState(720);
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    const el = outer.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setBox(Math.max(260, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const slots: Slot[] = ev.points.map((p, i) => ({ kind: "race", p, i }) as Slot);
  if (ev.now) slots.push({ kind: "now", r: ev.now, i: slots.length });

  const narrow = box < 560;
  const trendRow = ev.seasons.some((s) => s.trend) ? 17 : 0; // a second line of labels: each season's trend
  const height = (narrow ? 260 : 300) + trendRow;
  const m = { top: 30 + trendRow, right: 12, bottom: 30, left: narrow ? 46 : 54 };
  const gap = 14; // extra room between seasons, and before Now
  const breaks = ev.points.reduce((n, p, i) => n + (i > 0 && p.season_id !== ev.points[i - 1].season_id ? 1 : 0), 0)
    + (ev.now ? 1 : 0);
  const minSlot = narrow ? 26 : 30;
  const minWhole = narrow ? 20 : 26;
  const fitSlot = (box - m.left - m.right - breaks * gap) / slots.length;
  // Too many races for the screen: size the slots so the view opens on whole seasons, as many of the latest as fit,
  // instead of cutting one in half. A season too long for the screen by itself just scrolls.
  let wholeSlot = 0;
  if (fitSlot < minSlot) {
    let count = ev.now ? 1 : 0, gaps = ev.now ? 1 : 0;
    for (let i = ev.points.length - 1; i >= 0; i--) {
      count++;
      if (i > 0 && ev.points[i - 1].season_id === ev.points[i].season_id) continue;
      const w = (box - m.left - m.right - gaps * gap) / count;
      if (w < minWhole) break;
      wholeSlot = w;
      gaps++;
    }
  }
  const slotW = Math.min(140, wholeSlot || Math.max(minSlot, fitSlot));
  const used = m.left + m.right + slots.length * slotW + breaks * gap;
  const width = Math.max(box, Math.round(used));
  const H = height - m.top - m.bottom;

  // Start scrolled to the latest races when the chart is wider than the screen.
  useLayoutEffect(() => {
    const el = outer.current;
    if (el && width > box) el.scrollLeft = el.scrollWidth;
  }, [width, box, ev.event]);

  // x position of each slot's centre (left-aligned; a few races don't stretch across the whole width).
  const xs: number[] = [];
  let cursor = m.left;
  slots.forEach((s, k) => {
    const prev = slots[k - 1];
    if (k > 0 && (s.kind === "now" || (prev.kind === "race" && s.kind === "race" && s.p.season_id !== prev.p.season_id))) cursor += gap;
    xs.push(cursor + slotW / 2);
    cursor += slotW;
  });
  const plotRight = Math.min(width - m.right, cursor);

  const values = [
    ...ev.points.flatMap((p) => [p.time, p.pred_low ?? p.time, p.pred_high ?? p.time]),
    ...(ev.now ? [ev.now.low, ev.now.high] : []),
  ];
  let y0 = Math.min(...values), y1 = Math.max(...values);
  const span = Math.max(y1 - y0, y0 * 0.01, 0.2);
  y0 -= span * 0.06; y1 += span * 0.06;
  const step = niceStep(y1 - y0, 6);
  const decimals = step < 0.25 ? 1 : step < 1 ? (step === 0.25 ? 2 : 1) : 0;
  const ticks: number[] = [];
  for (let t = Math.ceil(y0 / step) * step; t <= y1 + 1e-9; t += step) ticks.push(Math.round(t * 100) / 100);
  const y = (t: number) => m.top + ((t - y0) / (y1 - y0)) * H; // faster (smaller) is higher

  const barW = Math.max(6, Math.min(14, slotW * 0.4));
  const tickW = barW + 8;

  // Season groups for the background bands and labels.
  const groups: { id: number; label: string; trend: TrendName | null; early: boolean; a: number; b: number }[] = [];
  ev.points.forEach((p, i) => {
    const g = groups[groups.length - 1];
    if (g && g.id === p.season_id) g.b = xs[i];
    else {
      const s = ev.seasons.find((x) => x.season_id === p.season_id);
      groups.push({ id: p.season_id, label: s?.label ?? "", trend: s?.trend ?? null, early: s?.early ?? false, a: xs[i], b: xs[i] });
    }
  });

  // One style of season name for the whole chart: the longest that fits every season.
  const bandW = (g: { a: number; b: number }) => g.b - g.a + slotW - 4;
  const names = [(l: string) => l, shortSeason, (l: string) => l.slice(0, 4)];
  const nameOf = names.find((f) => groups.every((g) => bandW(g) > f(g.label).length * 7.5 + 8));

  // Date labels: every race when there is room, otherwise every k-th.
  // The standing PR, marked in green (one race alone isn't a PR).
  const prId = ev.points.length > 1 ? ev.points.reduce((b, p) => (p.time < b.time ? p : b), ev.points[0]).id : null;

  const every = Math.max(1, Math.ceil((narrow ? 40 : 46) / slotW));

  const hs = hover !== null ? slots[hover] : null;
  function pick(clientX: number, svg: SVGSVGElement) {
    const px = clientX - svg.getBoundingClientRect().left;
    let best = 0;
    xs.forEach((x, k) => { if (Math.abs(x - px) < Math.abs(xs[best] - px)) best = k; });
    setHover(Math.abs(xs[best] - px) <= slotW ? best : null);
  }
  function onKey(e: React.KeyboardEvent) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    setHover((h) => (h === null ? slots.length - 1 : Math.max(0, Math.min(slots.length - 1, h + (e.key === "ArrowRight" ? 1 : -1)))));
  }

  const summary = `${eventName(ev.event)}: ${ev.points.length} races. `
    + ev.seasons.map((s) => (s.trend ? `${s.label}: ${trendWord(s)}. ` : "")).join("")
    + ev.points.map((p) => `${usDate(p.date)}${p.estimated ? " (estimated date)" : ""} ${fmtTime(p.time)}${p.predicted !== undefined ? `, predicted ${fmtTime(p.predicted)}` : ""}`).join("; ") + ".";

  const tipX = hs ? xs[hs.i] : 0;
  const tipLeftSide = tipX > width - 240;

  return (
    <>
    <div className="progress-chart-wrap" style={{ height }}>
    <div ref={outer} className="progress-chart">
      <div style={{ width, height, position: "relative" }}>
        <svg width={width} height={height} role="img" aria-label={summary} tabIndex={0} onKeyDown={onKey} onBlur={() => setHover(null)}>
          {/* season bands */}
          {groups.map((g, k) => {
            const w = bandW(g);
            return (
              <g key={`${g.id}-${k}`}>
                <rect x={g.a - slotW / 2 + 2} y={m.top - 4} width={w} height={H + 8} className="pc-season" />
                <text x={g.a - slotW / 2 + 6} y={m.top - 12 - trendRow} className="pc-label">
                  {nameOf ? nameOf(g.label) : names.map((f) => f(g.label)).find((l) => w > l.length * 7.5 + 8) ?? ""}
                </text>
                {/* left out where it would run into the next season; the table under the chart has every one */}
                {g.trend && w + gap > trendWord(g).length * 7.2 + 8 && (
                  <text x={g.a - slotW / 2 + 6} y={m.top - 12} className={`pc-label pc-trend ${g.trend}`}>{trendWord(g)}</text>
                )}
              </g>
            );
          })}
          {ev.now && <text x={xs[xs.length - 1] + slotW / 2 - 2} y={m.top - 12 - trendRow} textAnchor="end" className="pc-label">{slotW + gap < 100 ? "Today" : "Predicted Today"}</text>}

          {/* grid (the y-axis labels sit in their own layer, so they stay put when the chart scrolls) */}
          {ticks.map((t) => <line key={t} x1={m.left} x2={plotRight} y1={y(t)} y2={y(t)} className="pc-grid" />)}

          {/* the athlete's line, race to race within a season */}
          {groups.map((g, k) => {
            const pts = ev.points.map((p, i) => ({ p, i })).filter(({ p }) => p.season_id === g.id);
            return pts.length > 1 && (
              <polyline key={`l${k}`} points={pts.map(({ p, i }) => `${xs[i]},${y(p.time)}`).join(" ")} className="pc-path" />
            );
          })}

          {/* each slot: range, prediction, actual */}
          {slots.map((s, k) => {
            const x = xs[k];
            if (s.kind === "now") {
              return (
                <g key="now">
                  <rect x={x - barW / 2} y={y(s.r.low)} width={barW} height={Math.max(2, y(s.r.high) - y(s.r.low))} className="pc-range" />
                  <line x1={x - tickW / 2} x2={x + tickW / 2} y1={y(s.r.predicted)} y2={y(s.r.predicted)} className="pc-tick" />
                </g>
              );
            }
            const p = s.p;
            return (
              <g key={p.id}>
                {p.pred_low !== undefined && p.pred_high !== undefined && (
                  <rect x={x - barW / 2} y={y(p.pred_low)} width={barW} height={Math.max(2, y(p.pred_high) - y(p.pred_low))} className="pc-range" />
                )}
                {p.predicted !== undefined && <>
                  <line x1={x} x2={x} y1={y(p.predicted)} y2={y(p.time)} className="pc-gap" />
                  <line x1={x - tickW / 2} x2={x + tickW / 2} y1={y(p.predicted)} y2={y(p.predicted)} className="pc-tick" />
                </>}
                {p.id === prId && <circle cx={x} cy={y(p.time)} r={10} className="pc-pr-ring" />}
                <circle cx={x} cy={y(p.time)} r={p.id === prId ? 6 : 5} className={`pc-dot${p.id === prId ? " pr" : ""}${p.indoor ? " indoor" : ""}`} />
              </g>
            );
          })}

          {/* x labels: race dates */}
          {ev.points.map((p, k) => k % every === 0 && (
            <text key={`d${k}`} x={xs[k]} y={height - 10} textAnchor="middle" className="pc-axis">{monthDay(p.date)}</text>
          ))}

          {hs && <line x1={xs[hs.i]} x2={xs[hs.i]} y1={m.top - 4} y2={m.top + H + 4} className="pc-cross" />}
          <rect x={m.left} y={0} width={Math.max(0, plotRight - m.left)} height={height} fill="transparent"
            onPointerMove={(e) => pick(e.clientX, e.currentTarget.ownerSVGElement as SVGSVGElement)}
            onPointerDown={(e) => pick(e.clientX, e.currentTarget.ownerSVGElement as SVGSVGElement)}
            onPointerLeave={() => setHover(null)} />
        </svg>

        {hs && (
          <div className="pc-tip small" style={{ left: tipLeftSide ? undefined : tipX + 14, right: tipLeftSide ? width - tipX + 14 : undefined, top: 6 }}>
            {hs.kind === "race" ? (() => {
              const p = hs.p;
              return (
                <>
                  <div className="muted">{usDate(p.date)}{p.estimated ? " est." : ""}{p.indoor ? " · Indoor" : ""}</div>
                  {p.meet && <div className="pc-tip-meet">{p.meet}</div>}
                  <div className="pc-tip-row"><span>Actual</span><b className={windClass(p.wind)}>{fmtTime(p.mark)}{p.hand_timed && " h"}</b></div>
                  {p.predicted !== undefined && p.diff !== undefined ? <>
                    <div className="pc-tip-row"><span>Predicted</span><b>{fmtTime(p.predicted)}</b></div>
                    {p.pred_low !== undefined && p.pred_high !== undefined && (
                      <div className="pc-tip-row muted"><span>Likely Range</span><span>{fmtTime(p.pred_low)}–{fmtTime(p.pred_high)}</span></div>
                    )}
                    <div className="pc-tip-note">{p.diff === 0 ? "Right on the prediction." : `${fmtTime(Math.abs(p.diff))} ${p.diff < 0 ? "faster" : "slower"} than predicted${p.in_range ? "" : ", outside the range"}.`}</div>
                  </> : (ev.now !== null || ev.vs_app !== null)
                    ? <div className="pc-tip-note muted">No prediction: nothing was logged before this race.</div> : null}
                  {p.hand_timed && <div className="pc-tip-note muted">Plotted as {fmtTime(p.time)} FAT.</div>}
                </>
              );
            })() : (
              <>
                <div className="muted">If raced today</div>
                <div className="pc-tip-row"><span>Predicted</span><b>{fmtTime(hs.r.predicted)}</b></div>
                <div className="pc-tip-row muted"><span>Likely Range</span><span>{fmtTime(hs.r.low)}–{fmtTime(hs.r.high)}</span></div>
                {idle > 60 && <div className="pc-tip-note muted">Allows for {Math.round(idle / 30.4)} months since the last race.</div>}
              </>
            )}
          </div>
        )}
      </div>
    </div>
      <svg className="pc-yaxis" width={m.left} height={height} aria-hidden>
        <rect x={0} y={0} width={m.left} height={height} className="pc-yaxis-bg" />
        {ticks.map((t) => (
          <text key={t} x={m.left - 8} y={y(t)} dy="0.32em" textAnchor="end" className="pc-axis">{fmtTick(t, decimals)}</text>
        ))}
      </svg>
    </div>
    {width > box && <p className="pc-more muted small">Slide the chart to see earlier races.</p>}
    </>
  );
}
