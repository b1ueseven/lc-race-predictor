type Predicted = { predicted: number | null; range_low: number | null; range_high: number | null };

/** The same number as CLOSE in racepred/validation/close_calls.py. */
const TOO_CLOSE = 0.2;

/**
 * Two predicted times too close to say who wins: the gap is small next to how wide both likely ranges are.
 * Under this, the faster predicted teammate ran faster only about 6 times in 10 (reports/close_calls_v1.md).
 */
export function tooClose(a: Predicted, b: Predicted): boolean {
  if (a.predicted === null || b.predicted === null) return false;
  const width = (p: Predicted) => (p.range_high ?? 0) - (p.range_low ?? 0);
  return Math.abs(a.predicted - b.predicted) < TOO_CLOSE * Math.hypot(width(a), width(b));
}
