/** After a date that is only an estimate, worked out from race order. Fix Dates (Import) replaces it with the real one. */
export function Est({ when }: { when: boolean | undefined }) {
  return when ? <span className="muted small" title="Estimated from race order. Use Import, then Fix Dates, to put in the real date."> est.</span> : null;
}
