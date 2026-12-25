"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Wordmark } from "@/components/Brand";
import { DemoButton } from "@/components/Demo";
import { api, Me } from "@/lib/api";
import { SignupInfo } from "@/lib/founding";
import { AgreeBox } from "@/components/Terms";
import { syncAccountTheme, ThemePicker } from "@/components/Theme";

export default function LoginPage() {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [form, setForm] = useState({ email: "", password: "", name: "", team_name: "", invite_code: "" });
  const [inviteRequired, setInviteRequired] = useState(false);
  const [bySpot, setBySpot] = useState(false);  // new teams request a spot on /join instead
  const [emailReset, setEmailReset] = useState(false);
  const [terms, setTerms] = useState<string | null>(null);
  useEffect(() => {
    const signup = new URLSearchParams(window.location.search).has("signup");  // from the front page
    if (signup) setMode("signup");
    api<SignupInfo>("/auth/signup-info").then((r) => {
      setInviteRequired(r.invite_required);
      setEmailReset(r.email_reset);
      setTerms(r.terms_version);
      setBySpot(!!r.founding);
      if (r.founding && signup) window.location.replace("/join");
    }).catch(() => {});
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
        const me = await api<Me>("/auth/login", { method: "POST", json: { email: form.email, password: form.password } });
        if (me.theme) syncAccountTheme(me.theme);  // the coach's own color, before the next page paints
      } else {
        await api("/auth/signup", { method: "POST", json: { ...form, terms_version: terms ?? "" } });
      }
      window.location.href = "/";
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth">
      <div className="theme-auth"><ThemePicker /></div>
      <Link href="/welcome" className="auth-brand">
        <Wordmark />
      </Link>
      <div className="center-card panel">
      <h1>{mode === "login" ? "Coach Login" : "Set Up Your Team"}</h1>
      <p className="muted small">
        {mode === "login"
          ? "See what your athletes are capable of becoming."
          : "Creates your team with you as head coach. You can add assistant coaches after."}
      </p>
      {mode === "signup" && inviteRequired && (
        <p className="small" style={{ margin: "10px 0 0" }}>Sign-up is by invite for now, so you&apos;ll need an invite code.</p>
      )}
      <form onSubmit={submit} className="stack" style={{ gap: 14, marginTop: 18 }}>
        {mode === "signup" && (
          <>
            <label>Team or School Name<input value={form.team_name} onChange={set("team_name")} required /></label>
            <label>Your Name<input value={form.name} onChange={set("name")} required /></label>
            {inviteRequired && (
              <label>Invite Code<input value={form.invite_code} onChange={set("invite_code")} required autoComplete="off" /></label>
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
        {mode === "signup" && (terms ? <AgreeBox head /> : (
          <p className="muted small" style={{ margin: 0 }}>
            Creating a team includes its races and workouts, with names removed, in the data that improves everyone&apos;s
            predictions. Other teams never see your athletes. You can turn this off anytime in Team Settings.
          </p>
        ))}
        {error && <div className="err">{error}</div>}
        <button type="submit" disabled={busy} style={{ marginTop: 4 }}>{mode === "login" ? "Login" : "Create Team"}</button>
      </form>
      {mode === "login" && (
        <p className="muted small" style={{ marginTop: 16, marginBottom: 0 }}>
          {emailReset ? <Link href="/forgot-password">Forgot Password?</Link>
            : "Forgot your password? A head coach on your team can give you a new one from Team Settings."}
        </p>
      )}
      <p className="small" style={{ marginTop: 16 }}>
        {mode === "login" ? (
          <>New here? {bySpot ? <Link href="/join">Request a Spot</Link> : <button className="link" onClick={() => setMode("signup")}>Set Up a Team</button>}</>
        ) : (
          <>Have an account? <button className="link" onClick={() => setMode("login")}>Login</button></>
        )}
      </p>
      </div>
      <div className="auth-demo small">Just looking? <DemoButton className="link">Try the Demo Team</DemoButton></div>
    </div>
  );
}
