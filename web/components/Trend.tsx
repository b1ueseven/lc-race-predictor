import { TrendRow } from "@/lib/api";
import { pctChange } from "@/lib/format";

/** How much faster or slower the last few races are than earlier this season. Colored by the trend class around it. */
export function TrendPct({ r }: { r: TrendRow }) {
  const [amount, way] = pctChange(r.trend_pct);
  return <span className="trend-delta" title="Best of the last 3 races vs. earlier this season"><b>{amount}</b><span>{way}</span></span>;
}

/** Where the season best stands against the best before the season: "2.1% Behind Pre-Season Best". Never the trend. */
export function standing(pct: number, from: string) {
  if (pct === 0) return `Even With ${from}`;
  return `${Math.abs(pct).toFixed(1)}% ${pct < 0 ? "Ahead of" : "Behind"} ${from}`;
}

/** Beside someone who counts as Flat though they're slower, because their latest race was the fastest of the last few. */
export function ComingBack() {
  return <span className="small coming-back">Trending Back Up</span>;
}
