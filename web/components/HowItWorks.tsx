/** Longer explanations, tucked behind a link so pages lead with the numbers. */
export function HowItWorks({ children }: { children: React.ReactNode }) {
  return (
    <details className="how">
      <summary>How This Works</summary>
      <div className="muted small">{children}</div>
    </details>
  );
}
