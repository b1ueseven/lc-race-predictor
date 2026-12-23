import { TrendRow } from "@/lib/api";
import { fmtTime, pctChange } from "@/lib/format";

const W = 72, H = 34, PAD = 5;
const MIN_SPAN = 0.04; // the height covers at least 4% of the time, so a 0.1% change looks level

/**
 * An athlete's season in one small line, drawn so it always agrees with the percentage beside it.
 *
 * The line starts at the time the percentage is measured from (best before the season, or the first race;
 * also the dashed level) and follows the season best race by race, so it ends at the season best: above
 * the dashes is faster, below is slower. The faint dots are the races slower than that. Faster is higher.
 */
function Spark({ r }: { r: TrendRow }) {
  const times = r.times ?? [];
  const fromFirst = r.baseline_label === "First Race";
  const races = fromFirst ? times.slice(1) : times;
  if (races.length === 0) return <span className="spark" />;
  const best = races.reduce<number[]>((b, t) => [...b, Math.min(t, b[b.length - 1] ?? (fromFirst ? r.baseline : t))], []);
  const line = [r.baseline, ...best];
  const all = [r.baseline, ...races];
  const lo = Math.min(...all), hi = Math.max(...all);
  const span = Math.max(hi - lo, r.baseline * MIN_SPAN), top = (lo + hi - span) / 2;
  const x = (i: number) => PAD + (i * (W - 2 * PAD)) / (line.length - 1);
  const y = (t: number) => PAD + ((t - top) / span) * (H - 2 * PAD);
  const end = line.length - 1;
  const label = `${r.baseline_label} ${fmtTime(r.baseline)}, Season Best ${fmtTime(r.season_best)}. Races: ${times.map(fmtTime).join(", ")}`;
  return (
    <svg className="spark" width={W} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
      <title>{label}</title>
      <line x1={PAD} x2={W - PAD} y1={y(r.baseline)} y2={y(r.baseline)} />
      {races.map((t, i) => t > best[i] && <circle key={i} className="race" cx={x(i + 1)} cy={y(t)} r={1.75} />)}
      <polyline points={line.map((t, i) => `${x(i)},${y(t)}`).join(" ")} fill="none" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={x(end)} cy={y(line[end])} r={3.5} />
    </svg>
  );
}

/** The small line and how much faster or slower the season best is. Colored by the trend class around it. */
export function TrendMark({ r }: { r: TrendRow }) {
  const [amount, way] = pctChange(r.pct);
  return (
    <>
      <Spark r={r} />
      <span className="trend-delta" title={`Season Best vs ${r.baseline_label}`}><b>{amount}</b><span>{way}</span></span>
    </>
  );
}
