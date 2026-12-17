"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ThemePicker } from "@/components/Theme";

export default function LoginPage() {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [form, setForm] = useState({ email: "", password: "", name: "", team_name: "", invite_code: "" });
  const [inviteRequired, setInviteRequired] = useState(false);
  useEffect(() => {
    api<{ invite_required: boolean }>("/auth/signup-info").then((r) => setInviteRequired(r.invite_required)).catch(() => {});
  }, []);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "login") {
        await api("/auth/login", { method: "POST", json: { email: form.email, password: form.password } });
      } else {
        await api("/auth/signup", { method: "POST", json: form });
      }
      window.location.href = "/roster";
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth">
      <div className="theme-auth"><ThemePicker /></div>
      <div className="auth-brand">
        <span className="brand-mark" aria-hidden>RP</span>
        <span>Race Predictor</span>
      </div>
      <div className="center-card panel">
      <h1>{mode === "login" ? "Coach log in" : "Set up your team"}</h1>
      <p className="muted small">
        {mode === "login"
          ? "Predictions and improvement opportunities for your athletes."
          : "Creates your team with you as head coach. You can add assistant coaches after."}
      </p>
      <form onSubmit={submit} className="stack" style={{ gap: 14, marginTop: 18 }}>
        {mode === "signup" && (
          <>
            <label>Team or school name<input value={form.team_name} onChange={set("team_name")} required /></label>
            <label>Your name<input value={form.name} onChange={set("name")} required /></label>
            {inviteRequired && (
              <label>Invite code<input value={form.invite_code} onChange={set("invite_code")} required autoComplete="off" /></label>
            )}
          </>
        )}
        <label>Email<input type="email" value={form.email} onChange={set("email")} required autoComplete="email" /></label>
        <label>
          Password{mode === "signup" && " (at least 10 characters)"}
          <input type="password" value={form.password} onChange={set("password")} required
            minLength={mode === "signup" ? 10 : undefined}
            autoComplete={mode === "login" ? "current-password" : "new-password"} />
        </label>
        {error && <div className="err">{error}</div>}
        <button type="submit" disabled={busy} style={{ marginTop: 4 }}>{mode === "login" ? "Log in" : "Create team"}</button>
      </form>
      <p className="small" style={{ marginTop: 16 }}>
        {mode === "login" ? (
          <>New here? <button className="link" onClick={() => setMode("signup")}>Set up a team</button></>
        ) : (
          <>Have an account? <button className="link" onClick={() => setMode("login")}>Log in</button></>
        )}
      </p>
      </div>
    </div>
  );
}
