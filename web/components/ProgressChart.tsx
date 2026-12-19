"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { api, Progress, ProgressEvent, ProgressPoint, RangePoint, VsApp } from "@/lib/api";
import { eventName, fmtTime, usDate } from "@/lib/format";

/*
 * Progress chart for one athlete: pick an event, see every race across every season,
 * the season-best line joining each season's best, and the app's range shaded behind,
 * as it stood going into each race day, ending in today's range.
 * Faster is higher, so improvement reads as a line going up.
 */

const DAY = 86_400_000;
const toDay = (iso: string) => {
  const [y, m, d] = iso.split("-").map(Number);
  return Date.UTC(y, m - 1, d) / DAY;
};
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** Axis label for a time: "52", "52.5", "4:30", "4:30.5", with as many decimals as the tick step needs. */
function fmtTick(t: number, decimals: number) {
  if (t < 60) return t.toFixed(decimals);
  const m = Math.floor(t / 60);
  const s = t - m * 60;
  const ss = s.toFixed(decimals);
  return `${m}:${ss.padStart(decimals ? 3 + decimals : 2, "0")}`;
}

function niceStep(span: number, target: number) {
  const steps = [0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300];
  return steps.find((s) => span / s <= target) ?? 600;
}

function shortSeason(label: string) {
  return label.replace(/ Track$/, "").replace(" Cross Country", " XC");
}

/** "2.60 faster" / "0.30 slower" for a change in seconds (negative = faster). */
function changeText(change: number) {
  const v = fmtTime(Math.abs(change));
  return change < 0 ? `${v} faster` : change > 0 ? `${v} slower` : "Same";
}

const KIND_WORD = { xc: "cross country", indoor: "indoor", outdoor: "outdoor" } as const;

/** The kind of season most of this event's races are in: its season bests make the line. */
function mainKind(ev: ProgressEvent) {
  const n: Record<string, number> = {};
  for (const p of ev.points) {
    const k = ev.seasons.find((s) => s.season_id === p.season_id)?.kind ?? "outdoor";
    n[k] = (n[k] ?? 0) + 1;
  }
  return (Object.entries(n).sort((a, b) => b[1] - a[1])[0]?.[0] ?? "outdoor") as ProgressEvent["seasons"][number]["kind"];
}

const sbIdsOf = (ev: ProgressEvent) => new Set(ev.seasons.map((s) => s.best_id));

/** "0.27 faster than the app" / "0.40 slower than the app" for diff = actual - predicted. */
function vsText(diff: number) {
  return diff === 0 ? "Right on the app's prediction" : `${fmtTime(Math.abs(diff))} ${diff < 0 ? "faster" : "slower"} than the app`;
}

function vsCell(v: VsApp | null) {
  return v ? `Faster in ${v.faster} of ${v.races}` : "";
}

type View = "seasons" | "vs_app";

type Hover = { kind: "race"; p: ProgressPoint } | { kind: "now"; r: RangePoint };

export function ProgressPanel({ athleteId, version }: { athleteId: number; version: number }) {
  const [data, setData] = useState<Progress | null>(null);
  const [event, setEvent] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Progress>(`/athletes/${athleteId}/progress`).then((r) => {
      setData(r);
      setEvent((e) => (e && r.events.some((x) => x.event === e) ? e : r.events[0]?.event ?? null));
    }).catch((e) => setError(e.message));
  }, [athleteId, version]);

  if (error) return <div className="panel"><h2>Progress</h2><div className="err">{error}</div></div>;
  if (!data) return null;
  const ev = data.events.find((e) => e.event === event) ?? null;

  return (
    <div className="panel">
      <div className="row between" style={{ alignItems: "flex-start" }}>
        <div>
          <h2 style={{ margin: 0 }}>Progress</h2>
          <p className="muted small" style={{ margin: "2px 0 0" }}>Every season&apos;s races, with the app&apos;s range shaded behind. Faster is higher. Hover or tap a race for details.</p>
        </div>
      </div>
      {data.events.length === 0 ? <p className="muted">No races yet. Log or import races to see progress.</p> : (
        <>
          <div className="table-scroll" style={{ marginTop: 12 }}>
            <div className="tabs" style={{ marginBottom: 10 }}>
              {data.events.map((e) => (
                <button key={e.event} className={e.event === event ? "active" : ""} onClick={() => setEvent(e.event)}>
                  {eventName(e.event)}
                </button>
              ))}
            </div>
          </div>
          {ev && <EventProgress ev={ev} />}
        </>
      )}
    </div>
  );
}

function EventProgress({ ev }: { ev: ProgressEvent }) {
  const [view, setView] = useState<View>("seasons");
  const canCompare = ev.vs_app !== null;
  const best = ev.points.reduce((b, p) => (p.time < b.time ? p : b), ev.points[0]);
  const kind = mainKind(ev);
  const main = ev.seasons.filter((s) => s.kind === kind);
  const first = main[0];
  const last = main[main.length - 1];
  const otherKinds = [...new Set(ev.seasons.filter((s) => s.kind !== kind).map((s) => s.kind))];
  const anyHand = ev.points.some((p) => p.hand_timed);
  const hasBand = ev.band.length > 0 || ev.now !== null;

  return (
    <div className="stack" style={{ gap: 12 }}>
      <div className="progress-summary">
        <div><div className="muted small">Best</div><div className="stat">{fmtTime(best.time)}</div><div className="muted small">{usDate(best.date)}</div></div>
        {main.length > 1 && (
          <div><div className="muted small">Since {shortSeason(first.label)}</div>
            <div className="stat">{changeText(last.best - first.best)}</div>
            <div className="muted small">{KIND_WORD[kind]} season bests</div></div>
        )}
        {ev.now && (
          <div><div className="muted small">App&apos;s range today</div>
            <div className="stat">{fmtTime(ev.now.low)}–{fmtTime(ev.now.high)}</div>
            <div className="muted small">Current Fitness {fmtTime(ev.now.predicted)}</div></div>
        )}
        {ev.vs_app && (
          <div><div className="muted small">Vs the app&apos;s prediction</div>
            <div className="stat">Faster in {ev.vs_app.faster} of {ev.vs_app.races}</div>
            <div className="muted small">Average miss {fmtTime(ev.vs_app.avg_miss)} · {ev.vs_app.in_range} inside the range</div></div>
        )}
      </div>

      {canCompare && (
        <div className="segmented chart-view" role="group" aria-label="Chart view">
          <button className={view === "seasons" ? "on" : ""} onClick={() => setView("seasons")}>Season by season</button>
          <button className={view === "vs_app" ? "on" : ""} onClick={() => setView("vs_app")}>Actual vs app</button>
        </div>
      )}

      <div className="chart-legend small">
        {view === "seasons" && <span><svg width="22" height="10" aria-hidden><line x1="1" y1="5" x2="21" y2="5" className="pc-sb-line" /><circle cx="11" cy="5" r="3.5" className="pc-sb-dot" /></svg>{otherKinds.length ? `${KIND_WORD[kind][0].toUpperCase()}${KIND_WORD[kind].slice(1)} season best` : "Season best"}</span>}
        {view === "seasons" && otherKinds.map((k) => <span key={k}><svg width="12" height="10" aria-hidden><circle cx="6" cy="5" r="3.5" className="pc-sb-dot other" /></svg>{KIND_WORD[k][0].toUpperCase()}{KIND_WORD[k].slice(1)} season best</span>)}
        {view === "seasons" && <span><svg width="12" height="10" aria-hidden><circle cx="6" cy="5" r="3.5" className="pc-race" /></svg>Race</span>}
        {view === "seasons" && ev.points.some((p) => p.indoor && !sbIdsOf(ev).has(p.id)) && <span><svg width="12" height="10" aria-hidden><circle cx="6" cy="5" r="3.2" className="pc-race indoor" /></svg>Indoor</span>}
        {view === "vs_app" && <>
          <span><svg width="12" height="10" aria-hidden><circle cx="6" cy="5" r="3.5" className="pc-race actual" /></svg>Actual race</span>
          <span><svg width="22" height="10" aria-hidden><line x1="1" y1="5" x2="21" y2="5" className="pc-pred-line" /></svg>App&apos;s prediction going in</span>
          <span><svg width="10" height="14" aria-hidden><line x1="5" y1="1" x2="5" y2="13" className="pc-gap" /></svg>Difference</span>
        </>}
        {hasBand && <span><svg width="16" height="10" aria-hidden><rect x="1" y="1" width="14" height="8" rx="2" className="pc-band" /></svg>App&apos;s range going into each race</span>}
      </div>

      <Chart ev={ev} view={view} />

      {anyHand && <p className="muted small" style={{ margin: 0 }}>Hand times are plotted with the usual FAT adjustment added, so they line up with the app&apos;s range.</p>}

      <div className="table-scroll"><table>
        <thead><tr><th>Season</th><th className="num">Season Best</th><th className="num">Change</th>{canCompare && <th className="num">Vs App</th>}<th className="num">Races</th></tr></thead>
        <tbody>
          {[...ev.seasons].reverse().map((s) => (
            <tr key={s.season_id}>
              <td><span className="hide-mobile">{s.label}</span><span className="show-mobile-inline">{shortSeason(s.label)}</span></td>
              <td className="num">{fmtTime(s.best)}</td>
              <td className={`num ${s.change !== null && s.change < 0 ? "good-text" : "muted"}`}>
                {s.change === null ? (s.kind === kind ? "First season" : `First ${KIND_WORD[s.kind]} season`) : <>{s.change < 0 ? "▲ " : s.change > 0 ? "▼ " : ""}{changeText(s.change)}</>}
              </td>
              {canCompare && <td className="num nowrap">{vsCell(s.vs_app)}</td>}
              <td className="num">{ev.points.filter((p) => p.season_id === s.season_id).length}</td>
            </tr>
          ))}
        </tbody>
      </table></div>
    </div>
  );
}

function Chart({ ev, view }: { ev: ProgressEvent; view: View }) {
  const wrap = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);
  const [hover, setHover] = useState<Hover | null>(null);

  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(280, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  useEffect(() => setHover(null), [ev.event]);

  const narrow = width < 560;
  const height = narrow ? 240 : 320;
  const m = { top: 26, right: ev.now ? (narrow ? 20 : 28) : 14, bottom: 26, left: narrow ? 44 : 52 };
  const W = width - m.left - m.right;
  const H = height - m.top - m.bottom;

  const g = useMemo(() => {
    const days = ev.points.map((p) => toDay(p.date));
    let x0 = Math.min(...days);
    let x1 = Math.max(...days, ...(ev.now ? [toDay(ev.now.date)] : []));
    const padX = Math.max(10, (x1 - x0) * 0.03);
    x0 -= padX; x1 += padX;
    const times = [
      ...ev.points.map((p) => p.time),
      ...ev.band.flatMap((b) => [b.low, b.high]),
      ...(ev.now ? [ev.now.low, ev.now.high] : []),
    ];
    let y0 = Math.min(...times);
    let y1 = Math.max(...times);
    const span = Math.max(y1 - y0, y0 * 0.01, 0.2);
    y0 -= span * 0.08; y1 += span * 0.08;
    const step = niceStep(y1 - y0, 6);
    const decimals = step < 0.25 ? 1 : step < 1 ? (step === 0.25 ? 2 : 1) : 0;
    const ticks: number[] = [];
    for (let t = Math.ceil(y0 / step) * step; t <= y1 + 1e-9; t += step) ticks.push(Math.round(t * 100) / 100);
    return { x0, x1, y0, y1, ticks, decimals };
  }, [ev, narrow]);

  const x = (day: number) => m.left + ((day - g.x0) / (g.x1 - g.x0)) * W;
  const y = (t: number) => m.top + ((t - g.y0) / (g.y1 - g.y0)) * H; // smaller time (faster) is higher

  // Month ticks along the bottom.
  const xTicks = useMemo(() => {
    const maxTicks = Math.max(2, Math.floor(W / (narrow ? 70 : 90)));
    const start = new Date(g.x0 * DAY);
    const monthsSpan = (g.x1 - g.x0) / 30.4;
    const stepM = [1, 2, 3, 4, 6, 12, 24].find((s) => monthsSpan / s <= maxTicks) ?? 36;
    const out: { day: number; label: string }[] = [];
    let yy = start.getUTCFullYear(), mm = start.getUTCMonth() + 1;
    if (mm > 11) { mm = 0; yy += 1; }
    while (mm % stepM !== 0 && stepM <= 12) { mm += 1; if (mm > 11) { mm = 0; yy += 1; } }
    for (let i = 0; i < 60; i++) {
      const day = Date.UTC(yy, mm, 1) / DAY;
      if (day > g.x1) break;
      if (day >= g.x0) out.push({ day, label: stepM >= 12 ? String(yy) : `${MONTHS[mm]} '${String(yy).slice(2)}` });
      mm += stepM;
      while (mm > 11) { mm -= 12; yy += 1; }
    }
    return out;
  }, [g, W, narrow]);

  // Season backgrounds: the span of this event's races in each season.
  const seasonSpans = ev.seasons.map((s) => {
    const ds = ev.points.filter((p) => p.season_id === s.season_id).map((p) => toDay(p.date));
    return { ...s, a: x(Math.min(...ds) - 6), b: x(Math.max(...ds) + 6) };
  });

  // The range holds from one race day to the next (nothing changes in between), then to today.
  const bandPath = (() => {
    if (!ev.band.length) return "";
    const end = ev.now ? toDay(ev.now.date) : toDay(ev.points[ev.points.length - 1].date) + 3;
    const steps = ev.band.map((b, i) => ({ a: toDay(b.date), b: i + 1 < ev.band.length ? toDay(ev.band[i + 1].date) : end, lo: b.low, hi: b.high }));
    const top = steps.map((s, i) => `${i ? "L" : "M"}${x(s.a)},${y(s.lo)}L${x(s.b)},${y(s.lo)}`).join("");
    const bottom = [...steps].reverse().map((s) => `L${x(s.b)},${y(s.hi)}L${x(s.a)},${y(s.hi)}`).join("");
    return `${top}${bottom}Z`;
  })();

  // The app's prediction as a step line (the middle of the range), for the Actual vs app view.
  const predPath = (() => {
    if (!ev.band.length) return "";
    const end = ev.now ? toDay(ev.now.date) : toDay(ev.points[ev.points.length - 1].date) + 3;
    return ev.band.map((b, i) => {
      const a = toDay(b.date), bb = i + 1 < ev.band.length ? toDay(ev.band[i + 1].date) : end;
      return `${i ? "L" : "M"}${x(a)},${y(b.predicted)}L${x(bb)},${y(b.predicted)}`;
    }).join("") + (ev.now ? `L${x(end)},${y(ev.now.predicted)}` : "");
  })();

  const sbIds = new Set(ev.seasons.map((s) => s.best_id));
  const kind = mainKind(ev);
  const sbPoints = ev.seasons.map((s) => ({ x: x(toDay(s.best_date)), y: y(s.best), main: s.kind === kind }));
  const linePoints = sbPoints.filter((p) => p.main);
  const bandOn = new Map(ev.band.map((b) => [b.date, b]));

  function onMove(e: React.PointerEvent<SVGRectElement>) {
    const r = (e.currentTarget.ownerSVGElement as SVGSVGElement).getBoundingClientRect();
    const px = e.clientX - r.left, py = e.clientY - r.top;
    let bestD = Infinity;
    let h: Hover | null = null;
    for (const p of ev.points) {
      const d = Math.abs(x(toDay(p.date)) - px) * 3 + Math.abs(y(p.time) - py) * 0.5;
      if (d < bestD) { bestD = d; h = { kind: "race", p }; }
    }
    if (ev.now) {
      const d = Math.abs(x(toDay(ev.now.date)) - px) * 3 + Math.abs(y(ev.now.predicted) - py) * 0.5;
      if (d < bestD) h = { kind: "now", r: ev.now };
    }
    setHover(h);
  }

  // Keyboard: arrow keys step through races (and today).
  const order: Hover[] = [...ev.points.map((p) => ({ kind: "race", p }) as Hover), ...(ev.now ? [{ kind: "now", r: ev.now } as Hover] : [])];
  function onKey(e: React.KeyboardEvent) {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const i = hover ? order.findIndex((o) => (o.kind === "race" && hover.kind === "race" ? o.p.id === hover.p.id : o.kind === hover.kind)) : -1;
    const next = e.key === "ArrowRight" ? Math.min(order.length - 1, i + 1) : Math.max(0, i < 0 ? order.length - 1 : i - 1);
    setHover(order[next]);
  }

  const hx = hover ? x(toDay(hover.kind === "race" ? hover.p.date : hover.r.date)) : 0;
  const hy = hover ? y(hover.kind === "race" ? hover.p.time : hover.r.predicted) : 0;
  const tipLeft = hx > width * 0.6;

  const summary = `${eventName(ev.event)} progress: ${ev.seasons.map((s) => `${s.label} best ${fmtTime(s.best)}`).join("; ")}.`
    + (ev.now ? ` App's range today ${fmtTime(ev.now.low)} to ${fmtTime(ev.now.high)}.` : "");

  return (
    <div ref={wrap} className="progress-chart" style={{ height }}>
      <svg width={width} height={height} role="img" aria-label={summary} tabIndex={0} onKeyDown={onKey}
        onBlur={() => setHover(null)}>
        {/* seasons */}
        {seasonSpans.map((s, i) => {
          const w = s.b - s.a;
          const full = s.label, short = shortSeason(s.label);
          const text = full.length * 6.2 < w ? full : short.length * 6.2 < w ? short : short.slice(0, 4).length * 6.2 < w ? short.slice(0, 4) : "";
          return (
            <g key={s.season_id}>
              <rect x={s.a} y={m.top} width={w} height={H} rx={6} className={i % 2 ? "pc-season alt" : "pc-season"} />
              {text && <text x={s.a + 6} y={m.top - 8} className="pc-season-label">{text}</text>}
            </g>
          );
        })}
        {/* grid + y axis */}
        {g.ticks.map((t) => (
          <g key={t}>
            <line x1={m.left} x2={m.left + W} y1={y(t)} y2={y(t)} className="pc-grid" />
            <text x={m.left - 8} y={y(t)} dy="0.32em" textAnchor="end" className="pc-axis">{fmtTick(t, g.decimals)}</text>
          </g>
        ))}
        {xTicks.map((t) => (
          <text key={t.day} x={x(t.day)} y={height - 6} textAnchor="middle" className="pc-axis">{t.label}</text>
        ))}
        {/* the app's range */}
        {bandPath && <path d={bandPath} className="pc-band" />}
        {ev.now && (
          <g>
            <rect x={x(toDay(ev.now.date)) - 5} y={y(ev.now.low)} width={10} height={Math.max(2, y(ev.now.high) - y(ev.now.low))} rx={4} className="pc-now" />
            <line x1={x(toDay(ev.now.date)) - 7} x2={x(toDay(ev.now.date)) + 7} y1={y(ev.now.predicted)} y2={y(ev.now.predicted)} className="pc-now-mid" />
            <text x={x(toDay(ev.now.date))} y={m.top - 8} textAnchor="end" className="pc-season-label">Today</text>
          </g>
        )}
        {view === "seasons" ? (
          <>
            {/* races */}
            {ev.points.filter((p) => !sbIds.has(p.id)).map((p) => (
              <circle key={p.id} cx={x(toDay(p.date))} cy={y(p.time)} r={3.5} className={p.indoor ? "pc-race indoor" : "pc-race"} />
            ))}
            {/* season-by-season line */}
            {linePoints.length > 1 && <polyline points={linePoints.map((p) => `${p.x},${p.y}`).join(" ")} className="pc-sb-line" />}
            {sbPoints.map((p, i) => <circle key={i} cx={p.x} cy={p.y} r={4.5} className={p.main ? "pc-sb-dot" : "pc-sb-dot other"} />)}
          </>
        ) : (
          <>
            {/* actual vs the app's prediction going into each race */}
            {predPath && <path d={predPath} className="pc-pred-line" />}
            {ev.points.map((p) => p.predicted !== undefined && (
              <line key={`g${p.id}`} x1={x(toDay(p.date))} x2={x(toDay(p.date))} y1={y(p.predicted)} y2={y(p.time)} className="pc-gap" />
            ))}
            {ev.points.map((p) => (
              <circle key={p.id} cx={x(toDay(p.date))} cy={y(p.time)} r={4} className={p.indoor ? "pc-race actual indoor" : "pc-race actual"} />
            ))}
          </>
        )}
        {/* hover */}
        {hover && (
          <g pointerEvents="none">
            <line x1={hx} x2={hx} y1={m.top} y2={m.top + H} className="pc-cross" />
            <circle cx={hx} cy={hy} r={6} className="pc-focus" />
          </g>
        )}
        <rect x={m.left} y={0} width={W + m.right} height={height} fill="transparent"
          onPointerMove={onMove} onPointerDown={onMove} onPointerLeave={() => setHover(null)} />
      </svg>
      {hover && (
        <div className="pc-tip small" style={{ left: tipLeft ? undefined : hx + 12, right: tipLeft ? width - hx + 12 : undefined, top: Math.max(4, Math.min(hy - 30, height - 110)) }}>
          {hover.kind === "race" ? (() => {
            const p = hover.p;
            const range = bandOn.get(p.date);
            const isSb = sbIds.has(p.id);
            return (
              <>
                <div className="muted">{usDate(p.date)}{p.indoor ? " · Indoor" : ""}</div>
                {p.meet && <div className="pc-tip-meet">{p.meet}</div>}
                <div className="pc-tip-time">{fmtTime(p.mark)}{p.hand_timed && " h"}{isSb && <span className="badge sb">SB</span>}</div>
                {p.hand_timed && <div className="muted">Plotted as {fmtTime(p.time)} FAT</div>}
                {p.predicted !== undefined && p.diff !== undefined && (
                  <div className="pc-tip-vs">App predicted {fmtTime(p.predicted)}<br />{vsText(p.diff)}</div>
                )}
                {range && <div className="muted">App&apos;s range going in: {fmtTime(range.low)}–{fmtTime(range.high)}</div>}
              </>
            );
          })() : (
            <>
              <div className="muted">Today · Current Fitness</div>
              <div className="pc-tip-time">{fmtTime(hover.r.predicted)}</div>
              <div className="muted">Range {fmtTime(hover.r.low)}–{fmtTime(hover.r.high)}</div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
