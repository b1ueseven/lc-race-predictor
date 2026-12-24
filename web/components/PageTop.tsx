/** The top of every page but Home: its name on the team's color, and its controls (children) on black beside it. */
export function PageTop({ title, sub, back, className = "", children }: {
  title: React.ReactNode; sub?: React.ReactNode; back?: React.ReactNode; className?: string; children?: React.ReactNode;
}) {
  return (
    <header className="page-top no-print">
      <div className="top-name">
        {back && <div className="top-back">{back}</div>}
        <h1>{title}</h1>
        {sub && <div className="top-sub">{sub}</div>}
      </div>
      {children && <div className={`top-side ${className}`}>{children}</div>}
    </header>
  );
}
