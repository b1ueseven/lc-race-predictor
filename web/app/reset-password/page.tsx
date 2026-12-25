"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { syncAccountTheme } from "@/components/Theme";
import { api, ApiError, Me } from "@/lib/api";

/** Opened from the emailed link, which carries its token after the # so it is never sent with a page request. */
export default function ResetPasswordPage() {
  const [token, setToken] = useState<string | null>(null);  // null until the address has been read
  const [f, setF] = useState({ next: "", again: "" });
  const [error, setError] = useState("");
  const [dead, setDead] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    // Also when a second link is opened in the same tab, which doesn't reload the page.
    const read = () => { setToken(window.location.hash.slice(1)); setDead(false); setError(""); };
    read();
    window.addEventListener("hashchange", read);
    return () => window.removeEventListener("hashchange", read);
  }, []);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (f.next !== f.again) { setError("The new passwords don't match."); return; }
    setBusy(true);
    setError("");
    try {
      const me = await api<Me>("/auth/reset-password", { method: "POST", json: { token, password: f.next } });
      if (me.theme) syncAccountTheme(me.theme);
      window.location.replace("/");
    } catch (err) {
      if (err instanceof ApiError && err.status === 400) setDead(true);
      else setError((err as Error).message);
      setBusy(false);
    }
  }

  if (token === null) return null;
  if (!token || dead) {
    return (
      <AuthCard title="Link Expired">
        <p role="alert">This link has expired or was already used.</p>
        <p className="small"><Link href="/forgot-password">Get a New Link</Link></p>
        <p className="small"><Link href="/login">Back to Login</Link></p>
      </AuthCard>
    );
  }
  return (
    <AuthCard title="Choose a New Password">
      <p className="muted small">This logs you in here and out on your other devices.</p>
      <form onSubmit={submit} className="stack" style={{ gap: 14, marginTop: 18 }}>
        <label>New Password (at least 10 characters)<input type="password" value={f.next} onChange={set("next")} required minLength={10} maxLength={200} autoComplete="new-password" /></label>
        <label>New Password Again<input type="password" value={f.again} onChange={set("again")} required maxLength={200} autoComplete="new-password" /></label>
        {error && <div className="err" role="alert">{error}</div>}
        <button type="submit" disabled={busy} style={{ marginTop: 4 }}>Save Password</button>
      </form>
    </AuthCard>
  );
}
