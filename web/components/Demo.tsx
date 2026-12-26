"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, DEMO_BLOCKED } from "@/lib/api";
import { longDate } from "@/lib/format";

/**
 * Opens the demo team in this browser. A coach who is logged in keeps their own team.
 * A real link to /demo, so it also works for whatever can follow a link but can't press a button. It isn't a
 * next/link, which could load /demo ahead of time and put a visitor in the demo before they ask.
 */
export function DemoButton({ className = "", children }: { className?: string; children: React.ReactNode }) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<React.ReactNode>(null);

  async function open(e: React.MouseEvent) {
    if (e.ctrlKey || e.metaKey || e.shiftKey) return; // a new tab: the link does it
    e.preventDefault();
    if (busy) return;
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
      <a href="/demo" className={className === "link" ? "link-like" : `demo-go ${className}`} onClick={open} aria-busy={busy}>{busy ? "Opening…" : children}</a>
      {note && <span className="demo-note small" role="status">{note}</span>}
    </>
  );
}

/** On Home for a logged-in coach who opened the /demo link: why they see their own team, and the way to the demo. */
export function OwnTeamNote() {
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!new URLSearchParams(window.location.search).has("demo")) return;
    setShow(true);
    window.history.replaceState(null, "", "/"); // so a reload or a bookmark doesn't say it again
  }, []);
  if (!show) return null;

  async function leave() {
    try {
      await api("/auth/logout", { method: "POST" });
      window.location.href = "/demo";
    } catch (e) { setError((e as Error).message); }
  }

  return (
    <div className="small own-team-note" role="status">
      You&apos;re logged in, so the demo link opened your own team.{" "}
      <button type="button" className="link small" onClick={leave}>Log Out and See the Demo</button>
      {error && <div className="err">{error}</div>}
    </div>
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
