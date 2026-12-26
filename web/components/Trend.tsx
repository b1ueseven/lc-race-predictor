import { TrendRow } from "@/lib/api";
import { pctChange } from "@/lib/format";

/** How much faster or slower the last few races are than earlier this season. Colored by the trend class around it. */
export function TrendPct({ r }: { r: TrendRow }) {
  const [amount, way] = pctChange(r.trend_pct);
  return <span className="trend-delta" title="Lately vs. earlier this season"><b>{amount}</b><span>{way}</span></span>;
}

/** Beside a trend from only two races: most of those that say Declining are gone after the third. */
export function Early() {
  return <span className="badge early" title="From only two races, so it may well change with the next one">Early</span>;
}

/** In place of three zeros, until someone has raced their main event twice this season. */
export const TRENDS_START = "Trends start after two races in the same event this season.";

/** Where the season best stands against the best before the season: "2.1% Behind Pre-Season Best". Never the trend. */
export function standing(pct: number, from: string) {
  if (pct === 0) return `Even With ${from}`;
  return `${Math.abs(pct).toFixed(1)}% ${pct < 0 ? "Ahead of" : "Behind"} ${from}`;
}

/** Beside someone who counts as Flat though they're slower, because their latest race was the fastest of the last few. */
export function ComingBack() {
  return <span className="small coming-back">Trending Back Up</span>;
}
