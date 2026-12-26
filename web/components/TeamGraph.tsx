"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { TrendName, TrendRow } from "@/lib/api";
import { fmtTime, pctChange, progressLink } from "@/lib/format";
import { Early, standing } from "@/components/Trend";
import { useWidth } from "@/lib/useWidth";

/*
 * The whole team on one line: how far each athlete's season best is from their best before the season, in
 * their main event. Faster is to the right of the line, slower to the left. The color is something else: which way
 * their last few races are going, so a green mark on the left is behind last year and improving.
 * Names sit beside the marks where there's room, and a coach can hide them before showing the page to the team.
 */

type Runner = TrendRow & { trend: TrendName; faster: number };
type Mark = Runner & { x: number; y: number; label: string; left: boolean };

const HIDE_KEY = "gressen-hide-graph-names";
const LABEL_FROM = 640;   // narrower than this, marks only
const CROWD = 60;         // more athletes than this: shorter rows, and names only at the two ends
const ENDS = 8;
const MOST = 12;          // a mark past 12% sits at the edge, so one athlete can't squeeze the rest together
const FONT = 13;

/** Last names, with an initial where two athletes share one. */
function shortNames(rows: Runner[]) {
  const last = (r: Runner) => r.name.split(" ").slice(1).join(" ") || r.name;
  const count = new Map<string, number>();
  for (const r of rows) count.set(last(r), (count.get(last(r)) ?? 0) + 1);
  return new Map(rows.map((r) => [r.athlete_id, count.get(last(r))! > 1 && last(r) !== r.name ? `${r.name[0]}. ${last(r)}` : last(r)]));
}

let ruler: CanvasRenderingContext2D | null = null;
function textWidth(text: string) {
  ruler ??= document.createElement("canvas").getContext("2d");
  if (!ruler) return text.length * 8;
  ruler.font = `600 ${FONT}px ${getComputedStyle(document.body).fontFamily}`;
  return ruler.measureText(text).width;
}

function layout(rows: Runner[], width: number, named: boolean) {
  const crowd = rows.length > CROWD;
  const rowH = width < LABEL_FROM ? (crowd ? 10 : 17) : crowd ? 13 : named ? 25 : 19;
  const pad = named ? 112 : 12;
  const cap = (v: number) => Math.max(-MOST, Math.min(MOST, v));
  const lo = Math.min(-1.5, ...rows.map((r) => cap(r.faster))), hi = Math.max(1.5, ...rows.map((r) => cap(r.faster)));
  const x = (v: number) => pad + ((v - lo) / (hi - lo)) * (width - 2 * pad);
  const names = shortNames(rows);
  const order = [...rows].sort((a, b) => b.faster - a.faster);
  const shown = new Set((crowd ? [...order.slice(0, ENDS), ...order.slice(-ENDS)] : order).map((r) => r.athlete_id));

  // Furthest from the line first, each in the first row down with room for its mark and name.
  const taken: [number, number][][] = [];
  const top = 34;
  const marks = [...rows].sort((a, b) => Math.abs(b.faster) - Math.abs(a.faster)).map((r): Mark => {
    const label = named && shown.has(r.athlete_id) ? names.get(r.athlete_id)! : "";
    const at = x(cap(r.faster)), left = r.faster < 0;
    const reach = label ? textWidth(label) + 16 : 5;
    const [from, to] = left ? [at - reach, at + 4] : [at - 4, at + reach];
    let i = 0;
    while (taken[i]?.some(([a, b]) => from < b && to > a)) i++;
    (taken[i] ??= []).push([from, to]);
    return { ...r, x: at, y: top + i * rowH, label, left };
  });
  const base = top + taken.length * rowH + 6;
  return { marks, x, lo, hi, base, rowH, markH: rowH - (crowd ? 2.5 : 5), height: base + 30 };
}

export function TeamGraph({ improving, flat, declining, only }: Record<TrendName, TrendRow[]> & { only?: React.ReactNode }) {
  const router = useRouter();
  const [box, width] = useWidth<HTMLDivElement>();
  const [hidden, setHidden] = useState(false);
  const [picked, setPicked] = useState<number | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [fonts, setFonts] = useState(0); // names are measured again once the typeface has loaded

  useEffect(() => {
    try { setHidden(localStorage.getItem(HIDE_KEY) === "1"); } catch {}
    document.fonts?.ready.then(() => setFonts((n) => n + 1));
  }, []);
  function toggleNames() {
    setHidden(!hidden);
    setPicked(null); setHover(null);
    try { localStorage.setItem(HIDE_KEY, hidden ? "0" : "1"); } catch {}
  }

  const rows = useMemo(() => ([["improving", improving], ["flat", flat], ["declining", declining]] as const)
    .flatMap(([trend, list]) => list.map((r): Runner => ({ ...r, trend, faster: -r.pct }))), [improving, flat, declining]);
  const wide = width >= LABEL_FROM;
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const g = useMemo(() => (width ? layout(rows, width, wide && !hidden) : null), [rows, width, wide, hidden, fonts]);
  if (rows.length === 0) return null;

  const who = g?.marks.find((m) => m.athlete_id === (hover ?? picked)) ?? null;
  const every = wide ? 1 : 2;

  function nearest(e: React.MouseEvent) {
    const r = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - r.left, py = e.clientY - r.top;
    let best: number | null = null, d = 26;
    for (const m of g!.marks) {
      // A name counts as part of its mark.
      const w = m.label ? textWidth(m.label) + 8 : 0;
      const dx = Math.max((m.left ? m.x - w : m.x) - px, px - (m.left ? m.x : m.x + w), 0);
      const dist = Math.hypot(dx, py - (m.y + g!.markH / 2));
      if (dist < d) { d = dist; best = m.athlete_id; }
    }
    return best;
  }
  function onKey(e: React.KeyboardEvent) {
    if (e.key === "Enter" && picked !== null) { router.push(progressLink(picked, rows.find((r) => r.athlete_id === picked)!.event)); return; }
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    const line = [...g!.marks].sort((a, b) => a.faster - b.faster);
    const at = line.findIndex((m) => m.athlete_id === picked), step = e.key === "ArrowRight" ? 1 : -1;
    setPicked(line[at < 0 ? (step > 0 ? 0 : line.length - 1) : Math.max(0, Math.min(line.length - 1, at + step))].athlete_id);
  }

  const summary = `${rows.length} athletes against their pre-season best. Lately, ${improving.length} are improving, ${flat.length} flat and ${declining.length} declining.`;
  return (
    <section className="panel team-graph">
      <h2>Against Pre-Season Best{only}</h2>
      <div ref={box}>
        {g && (
          <svg width={width} height={g.height} role="img" aria-label={`${summary} Use the arrow keys to go through them.`} tabIndex={0}
            onKeyDown={onKey} onClick={(e) => { setHover(null); setPicked(nearest(e)); }}
            onPointerMove={(e) => { if (e.pointerType === "mouse" && !hidden) setHover(nearest(e)); }} onPointerLeave={() => setHover(null)}>
            <rect className="tg-line" x={g.x(0) - 1.5} y={0} width={3} height={g.base + 14} />
            {g.marks.map((m) => (
              <g key={m.athlete_id} className={m.trend}>
                <rect className="tg-mark" x={m.x - 2} y={m.y} width={4} height={g.markH} />
                {m.label && <text className="tg-name" x={m.x + (m.left ? -7 : 7)} y={m.y + g.markH / 2} dy=".35em" textAnchor={m.left ? "end" : "start"}>{m.label}</text>}
              </g>
            ))}
            {who && <rect className="tg-ring" x={who.x - 6} y={who.y - 4} width={12} height={g.markH + 8} />}
            {Array.from({ length: Math.floor(g.hi * 2) - Math.ceil(g.lo * 2) + 1 }, (_, i) => (Math.ceil(g.lo * 2) + i) / 2).map((v) => (
              <g key={v}>
                <line className="tg-tick" x1={g.x(v)} x2={g.x(v)} y1={g.base} y2={g.base + (v % 1 ? 5 : 10)} />
                {v !== 0 && v % every === 0 && <text className="tg-axis" x={g.x(v)} y={g.base + 25} textAnchor="middle">{Math.abs(v)}%</text>}
              </g>
            ))}
            <text className="tg-cap" x={g.x(0) + 9} y={13}>Faster{wide || g.x(0) < width / 2 ? " Than Pre-Season" : ""}</text>
            <text className="tg-cap" x={g.x(0) - 9} y={13} textAnchor="end">Slower</text>
          </svg>
        )}
      </div>
      <div className="tg-foot small">
        <span role="status">
          {who ? <Who m={who} /> : <span className="muted">Each mark is an athlete&apos;s season best in their main event. Color is their last few races:{" "}
            <span className="nowrap"><b className="good-text">improving</b>, <b className="warn-text">flat</b> or <b className="bad-text">declining</b>.</span>{" "}
            {wide ? "Click" : "Tap"} one to see who it is.</span>}
        </span>
        {wide && <button type="button" className="link small nowrap" onClick={toggleNames}>{hidden ? "Show Names" : "Hide Names"}</button>}
      </div>
    </section>
  );
}

function Who({ m }: { m: Mark }) {
  const [amount, way] = pctChange(m.trend_pct);
  return (
    <span className={m.trend}>
      <Link prefetch={false} href={progressLink(m.athlete_id, m.event)}><b>{m.name}</b></Link> · {m.event_name} · SB {fmtTime(m.season_best)} ·{" "}
      <b className="trend-text">{way === "Same" ? "Same" : `${amount} ${way}`} Lately</b>{m.early && <Early />}{" "}
      <span className="muted">({standing(m.pct, m.baseline_label)})</span>
    </span>
  );
}
