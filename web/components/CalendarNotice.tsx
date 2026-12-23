"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, CalendarNews, CalendarStatus } from "@/lib/api";
import { longDate, usDate } from "@/lib/format";

const SHOWN = 3;

function line(n: CalendarNews): string {
  if (n.kind === "moved") return `${n.name} moved from ${usDate(n.from!)} to ${usDate(n.date)}`;
  if (n.kind === "renamed") return `${n.from} is now ${n.name}`;
  if (n.kind === "cancelled") return `${n.name}, ${usDate(n.date)}, is canceled`;
  return `New: ${n.name}, ${usDate(n.date)}`;
}

/** Changes the last check of the team's calendar found, until a coach reviews or dismisses them. */
export default function CalendarNotice({ showProblem = false }: { showProblem?: boolean }) {
  const [status, setStatus] = useState<CalendarStatus | null>(null);
  const [error, setError] = useState("");
  // Extra information only: if it can't load, the page around it still works.
  useEffect(() => { api<CalendarStatus>("/calendar").then(setStatus).catch(() => {}); }, []);

  async function dismiss() {
    setError("");
    try { await api("/calendar/dismiss", { method: "POST" }); setStatus((s) => s && { ...s, news: [] }); }
    catch (err) { setError((err as Error).message); }
  }

  if (status?.news.length) {
    const n = status.news.length;
    return (
      <div className="panel next-meet">
        <div style={{ minWidth: 0 }}>
          <h2 style={{ margin: 0 }}>{n} Calendar {n === 1 ? "Change" : "Changes"}</h2>
          {status.news.slice(0, SHOWN).map((x) => <div key={x.key} className="small">{line(x)}</div>)}
          {n > SHOWN && <div className="small muted">and {n - SHOWN} more</div>}
          {error && <div className="err" role="alert">{error}</div>}
        </div>
        <div className="row">
          <Link href="/meets/import"><button type="button">Review</button></Link>
          <button type="button" className="secondary" onClick={dismiss}>Dismiss</button>
        </div>
      </div>
    );
  }
  if (showProblem && status?.error) {
    return (
      <p className="muted small" style={{ margin: 0 }}>
        The calendar check{status.checked_at && ` on ${longDate(status.checked_at)}`} didn&apos;t work. <Link href="/meets/import">Try Again</Link>
      </p>
    );
  }
  return null;
}
