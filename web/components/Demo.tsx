"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, DEMO_BLOCKED } from "@/lib/api";
import { longDate } from "@/lib/format";

/** Opens the demo team in this browser. A coach who is logged in keeps their own team. */
export function DemoButton({ className, children }: { className?: string; children: React.ReactNode }) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<React.ReactNode>(null);

  async function open() {
    setBusy(true);
    setNote(null);
    try {
      const { demo } = await api<{ demo: boolean }>("/demo/start", { method: "POST" });
      if (demo) { window.location.href = "/"; return; }
      setNote(<>You&apos;re logged in. Log out to see the demo team, or <Link href="/">open your team</Link>.</>);
    } catch {
      setNote("The demo didn't open. Try again in a moment.");
    }
    setBusy(false);
  }

  return (
    <>
      <button type="button" className={className} onClick={open} disabled={busy}>{busy ? "Opening…" : children}</button>
      {note && <span className="demo-note small" role="status">{note}</span>}
    </>
  );
}

/** Across the top of every page in the demo team, and the reason when a change isn't saved. */
export function DemoBar({ today }: { today: string }) {
  const [blocked, setBlocked] = useState(0); // counts tries, so a second one restarts the timer

  useEffect(() => {
    const on = () => setBlocked((n) => n + 1);
    window.addEventListener(DEMO_BLOCKED, on);
    return () => window.removeEventListener(DEMO_BLOCKED, on);
  }, []);
  useEffect(() => {
    if (!blocked) return;
    const t = setTimeout(() => setBlocked(0), 7000);
    return () => clearTimeout(t);
  }, [blocked]);

  return (
    <>
      <div className="demo-bar no-print">
        <span><b>Demo Team.</b> Made-up athletes, shown as of {longDate(today)}. Look anywhere; changes aren&apos;t saved.</span>
        <Link href="/login?signup">Set Up Your Team</Link>
      </div>
      {blocked > 0 && (
        <div className="demo-toast" role="status">
          <span>This is the demo team, so that wasn&apos;t saved.</span>
          <Link href="/login?signup">Set Up Your Team</Link>
          <button type="button" className="ghost" aria-label="Dismiss" onClick={() => setBlocked(0)}>×</button>
        </div>
      )}
    </>
  );
}
