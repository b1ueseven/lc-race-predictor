"use client";

import { MeetEntryRow } from "@/lib/api";
import { useWidth } from "@/lib/useWidth";

const STEPS = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 30, 60, 120];

function label(t: number) {
  if (t < 60) return String(+t.toFixed(1));
  const s = Math.round(t * 10) / 10;
  return `${Math.floor(s / 60)}:${(s % 60).toFixed(s % 1 ? 1 : 0).padStart(s % 1 ? 4 : 2, "0")}`;
}

/** Every result in one event on the same scale. The table under it has the times, so this is only drawn. */
export function ResultStrip({ rows }: { rows: MeetEntryRow[] }) {
  const [box, W] = useWidth<HTMLDivElement>();
  const ran = rows.filter((r) => r.result !== null) as (MeetEntryRow & { result: number })[];
  if (ran.length < 2) return null;
  const times = ran.map((r) => r.result);
  let fast = Math.min(...times), slow = Math.max(...times);
  const pad = Math.max((slow - fast) * 0.05, fast * 0.006);
  fast -= pad; slow += pad;
  const x = (t: number) => 4 + ((slow - t) / (slow - fast)) * (W - 8);
  const wide = W > 500;
  const step = STEPS.find((s) => (slow - fast) / s <= (wide ? 44 : 22)) ?? 300;
  const named = STEPS.find((s) => s >= step && (slow - fast) / s <= (wide ? 10 : 5) && Math.abs(s / step - Math.round(s / step)) < 1e-6) ?? 300;
  const ticks = Array.from({ length: Math.floor(slow / step) - Math.ceil(fast / step) + 1 }, (_, i) => (Math.ceil(fast / step) + i) * step);
  return (
    <div className="result-strip" ref={box} aria-hidden>
      <svg width={W} height={48}>
        {W > 0 && <>
          {ticks.map((t) => {
            const main = Math.abs(t / named - Math.round(t / named)) < 1e-6;
            return (
              <g key={t}>
                <line className="tg-tick" x1={x(t)} x2={x(t)} y1={25} y2={main ? 33 : 29} />
                {main && x(t) > 14 && x(t) < W - 14 && <text className="tg-axis" x={x(t)} y={46} textAnchor="middle">{label(t)}</text>}
              </g>
            );
          })}
          {ran.map((r) => <rect key={r.id} className={`rs-mark${r.pr ? " pr" : ""}`} x={x(r.result) - 2} y={2} width={4} height={21} />)}
        </>}
      </svg>
    </div>
  );
}
