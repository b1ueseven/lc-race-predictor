"use client";

import Link from "next/link";
import { useState } from "react";
import { AuthCard } from "@/components/AuthCard";
import { api } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/auth/forgot-password", { method: "POST", json: { email } });
      setSent(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title={sent ? "Check Your Email" : "Forgot Password"}>
      {sent ? (
        <div role="status">
          <p className="wrap">If {email} has an account, a link to choose a new password is on its way. It works for 60 minutes.</p>
          <p className="muted small">Not there in a few minutes? Look in your spam folder, or ask a head coach on your team to reset it.</p>
          <p className="small"><button className="link" onClick={() => setSent(false)}>Try Again</button></p>
        </div>
      ) : (
        <>
          <p className="muted small">Enter the email you log in with. We&apos;ll send you a link to choose a new password.</p>
          <form onSubmit={submit} className="stack" style={{ gap: 14, marginTop: 18 }}>
            <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" /></label>
            {error && <div className="err" role="alert">{error}</div>}
            <button type="submit" disabled={busy} style={{ marginTop: 4 }}>{busy ? "Sending" : "Send Link"}</button>
          </form>
        </>
      )}
      <p className="small" style={{ marginTop: 16 }}><Link href="/login">Back to Login</Link></p>
    </AuthCard>
  );
}
