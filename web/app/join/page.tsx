"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Wordmark } from "@/components/Brand";
import { DemoButton } from "@/components/Demo";
import { AgreeBox } from "@/components/Terms";
import { ThemePicker } from "@/components/Theme";
import { LoadError } from "@/components/LoadError";
import { api } from "@/lib/api";
import { freeLength, FoundingOffer, SignupInfo, useSignupInfo } from "@/lib/founding";

type Spot = { team_name: string; name: string; email: string; free_months: number };

/*
 * Where a new team starts while founding team spots are offered. /join asks for a spot. /join#<token>, the link an
 * approved coach gets, sets up their team: the token stays after the # so it never reaches a server's logs.
 */
export default function JoinPage() {
  const [token, setToken] = useState("");
  const [spot, setSpot] = useState<Spot | null>(null);
  const [offer, setOffer] = useState<FoundingOffer | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    async function start() {
      const t = window.location.hash.slice(1);
      setError(""); setSpot(null); setToken(t);
      try {
        if (t) return setSpot(await api<Spot>("/founding/link", { method: "POST", json: { token: t } }));
        const { founding } = await api<SignupInfo>("/auth/signup-info");
        if (founding) setOffer(founding);
        else window.location.replace("/login?signup");
      } catch (err) { setError((err as Error).message); }
    }
    start();
    window.addEventListener("hashchange", start);  // the link opened in a tab already on this page
    return () => window.removeEventListener("hashchange", start);
  }, []);

  return (
    <div className="auth">
      <div className="theme-auth"><ThemePicker /></div>
      <Link href="/welcome" className="auth-brand"><Wordmark /></Link>
      <div className="center-card panel">
        {spot ? <SetUp token={token} spot={spot} />
          : error ? <><h1>Set Up Your Team</h1><LoadError error={error} /></>
          : offer ? <Ask offer={offer} />
          : <p className="muted">Loading…</p>}
        <p className="small" style={{ marginTop: 16 }}>Have an account? <Link href="/login">Login</Link></p>
      </div>
      <div className="auth-demo small">Just looking? <DemoButton className="link">Try the Demo Team</DemoButton></div>
    </div>
  );
}

function Ask({ offer }: { offer: FoundingOffer }) {
  const [form, setForm] = useState({ team_name: "", name: "", email: "" });
  const [sent, setSent] = useState<{ waitlist: boolean } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError("");
    try { setSent(await api<{ waitlist: boolean }>("/founding/requests", { method: "POST", json: form })); }
    catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  if (sent) {
    return (
      <div role="status">
        <h1>{sent.waitlist ? "You're on the Waitlist" : "Request Sent"}</h1>
        <p style={{ margin: "10px 0 0" }}>
          {sent.waitlist
            ? <>Every founding spot is taken right now. If one opens for {form.team_name}, you&apos;ll hear from us at <b className="wrap">{form.email}</b>.</>
            : <>Once {form.team_name} is approved, you&apos;ll get a link at <b className="wrap">{form.email}</b> to set up your team.</>}
        </p>
      </div>
    );
  }
  return (
    <>
      <h1>{offer.full ? "Join the Waitlist" : "Request a Spot"}</h1>
      <p className="muted small">
        {offer.full
          ? "Every founding spot is taken. Join the waitlist and you'll hear from us if one opens."
          : `Gressen is opening to ${offer.spots} founding teams, free for ${freeLength(offer.free_months)}.`}
      </p>
      <form onSubmit={submit} className="stack" style={{ gap: 14, marginTop: 18 }}>
        <label>Team or School Name<input value={form.team_name} onChange={set("team_name")} required minLength={2} maxLength={200} autoComplete="organization" /></label>
        <label>Your Name<input value={form.name} onChange={set("name")} required maxLength={200} autoComplete="name" /></label>
        <label>Email<input type="email" value={form.email} onChange={set("email")} required autoComplete="email" /></label>
        {error && <div className="err" role="alert">{error}</div>}
        <button type="submit" disabled={busy} style={{ marginTop: 4 }}>{offer.full ? "Join the Waitlist" : "Request a Spot"}</button>
      </form>
    </>
  );
}

function SetUp({ token, spot }: { token: string; spot: Spot }) {
  const terms = useSignupInfo()?.terms_version;
  const [form, setForm] = useState({ team_name: spot.team_name, name: spot.name, password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      await api("/founding/setup", { method: "POST", json: { ...form, token, terms_version: terms ?? "" } });
      window.location.href = "/";
    } catch (err) { setError((err as Error).message); setBusy(false); }
  }

  return (
    <>
      <h1>Set Up Your Team</h1>
      <p className="muted small">
        You&apos;re in as a founding team, free for {freeLength(spot.free_months)}. You&apos;ll be the head coach and can add
        assistant coaches after.
      </p>
      <form onSubmit={submit} className="stack" style={{ gap: 14, marginTop: 18 }}>
        <label>Team or School Name<input value={form.team_name} onChange={set("team_name")} required minLength={2} maxLength={200} /></label>
        <label>Your Name<input value={form.name} onChange={set("name")} required maxLength={200} autoComplete="name" /></label>
        <label>Email<input type="email" value={spot.email} readOnly autoComplete="username" /></label>
        <label>Password (at least 10 characters)
          <input type="password" value={form.password} onChange={set("password")} required minLength={10} maxLength={200} autoComplete="new-password" />
        </label>
        {terms ? <AgreeBox head /> : <p className="muted small" style={{ margin: 0 }}>
          Creating a team includes its races and workouts, with names removed, in the data that improves everyone&apos;s
          predictions. Other teams never see your athletes. You can turn this off anytime in Team Settings.
        </p>}
        {error && <div className="err" role="alert">{error}</div>}
        <button type="submit" disabled={busy} style={{ marginTop: 4 }}>Create Team</button>
      </form>
    </>
  );
}
