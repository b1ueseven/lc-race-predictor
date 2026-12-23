/** Last few races in the main event. Faster is higher, so improving lines go up. */
export function Spark({ values, tone, label }: { values: number[]; tone: "good" | "warn"; label: string }) {
  if (values.length < 2) return <span className="spark" />;
  const w = 64, h = 24, pad = 4;
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const pts = values.map((v, i) => [pad + (i * (w - 2 * pad)) / (values.length - 1), pad + ((v - lo) / span) * (h - 2 * pad)]);
  const last = pts[pts.length - 1];
  return (
    <svg className={`spark ${tone}`} width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={label}>
      <title>{label}</title>
      <polyline points={pts.map((p) => p.join(",")).join(" ")} fill="none" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={last[0]} cy={last[1]} r={3} />
    </svg>
  );
}
