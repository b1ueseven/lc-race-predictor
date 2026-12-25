/** Longer explanations, tucked behind a link so pages lead with the numbers. */
export function HowItWorks({ title = "How This Works", children }: { title?: string; children: React.ReactNode }) {
  return (
    <details className="how">
      <summary>{title}</summary>
      <div className="muted small">{children}</div>
    </details>
  );
}
