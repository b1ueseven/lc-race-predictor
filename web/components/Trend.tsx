import { TrendRow } from "@/lib/api";
import { pctChange } from "@/lib/format";

/** How much faster or slower the season best is. Colored by the trend class around it. */
export function TrendPct({ r }: { r: TrendRow }) {
  const [amount, way] = pctChange(r.pct);
  return <span className="trend-delta" title={`Season Best vs. ${r.baseline_label}`}><b>{amount}</b><span>{way}</span></span>;
}
