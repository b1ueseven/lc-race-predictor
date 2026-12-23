"use client";

import { useState } from "react";
import { api, Me } from "@/lib/api";

/** Change your own password. Used on the account page and when replacing a temporary password. */
export function PasswordForm({ email, currentLabel = "Current Password", button = "Change Password", onDone }: {
  email: string; currentLabel?: string; button?: string; onDone: (me: Me) => void;
}) {
  const [f, setF] = useState({ current: "", next: "", again: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (f.next !== f.again) { setError("The new passwords don't match."); return; }
    setBusy(true);
    setError("");
    try {
      const me = await api<Me>("/auth/password", { method: "PUT", json: { current_password: f.current, new_password: f.next } });
      setF({ current: "", next: "", again: "" });
      onDone(me);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="stack password-form" style={{ gap: 14, marginTop: 18 }}>
      {/* Tells password managers which login to update. */}
      <input type="email" value={email} readOnly hidden autoComplete="username" />
      <label>{currentLabel}<input type="password" value={f.current} onChange={set("current")} required maxLength={200} autoComplete="current-password" /></label>
      <label>New Password (at least 10 characters)<input type="password" value={f.next} onChange={set("next")} required minLength={10} maxLength={200} autoComplete="new-password" /></label>
      <label>New Password Again<input type="password" value={f.again} onChange={set("again")} required maxLength={200} autoComplete="new-password" /></label>
      {error && <div className="err" role="alert">{error}</div>}
      <button type="submit" disabled={busy} style={{ marginTop: 4 }}>{button}</button>
    </form>
  );
}
