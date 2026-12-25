"use client";

import Link from "next/link";
import { useState } from "react";
import { TeamData } from "@/components/TeamData";
import { api, Me } from "@/lib/api";

/*
 * Agreeing to the Terms of Use and Privacy Policy (server/coach_api/terms.py). Shown only once those are switched on.
 */

const DATA = "Your team's races and workouts help improve predictions for every team. This is part of using Gressen. Names aren't used, and other teams never see your athletes.";

export function TermsLinks() {
  return <><Link href="/terms">Terms of Use</Link> · <Link href="/privacy">Privacy Policy</Link></>;
}

/** The checkbox inside a form. The browser won't send the form until it's ticked. */
export function AgreeBox({ head }: { head: boolean }) {
  return (
    <>
      {head && <p className="muted small" style={{ margin: 0 }}>{DATA}</p>}
      <label className="check small agree">
        <input type="checkbox" required />
        <span>
          {head && "My school allows me to use Gressen with our athletes' information, and "}I agree to the{" "}
          <a href="/terms" target="_blank">Terms of Use</a> and <a href="/privacy" target="_blank">Privacy Policy</a>
          {head && " for our team"}.
        </span>
      </label>
    </>
  );
}

/** In place of every page, until a coach who already has an account agrees. */
export function AgreeForm({ me, onDone, logout }: { me: Me; onDone: (me: Me) => void; logout: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const head = me.role === "head";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError("");
    try { onDone(await api<Me>("/auth/agree", { method: "POST", json: { terms_version: me.terms_version } })); }
    catch (err) { setError((err as Error).message); setBusy(false); }
  }

  return (
    <div className="auth">
      <div className="center-card panel">
        <h1>Terms of Use</h1>
        <p className="muted small">Please read and agree to these to keep using Gressen with {me.team_name}.</p>
        <form onSubmit={submit} className="stack" style={{ gap: 14, marginTop: 18 }}>
          {head && !me.share_for_models && (
            <p className="small" style={{ margin: 0 }}>
              <b>Your team&apos;s data is left out right now.</b> If you agree, it will be included from now on, with what you&apos;ve
              already logged.
            </p>
          )}
          <AgreeBox head={head} />
          {error && <div className="err" role="alert">{error}</div>}
          <button type="submit" disabled={busy} style={{ marginTop: 4 }}>Agree and Continue</button>
        </form>
        <p className="small" style={{ marginTop: 16 }}>
          {head && !leaving && <><button className="link" onClick={() => setLeaving(true)}>Download or Delete Team Data</button> · </>}
          <button className="link" onClick={logout}>Logout</button>
        </p>
      </div>
      {leaving && <div className="center-card"><TeamData team={me.team_name} share={me.share_for_models} /></div>}
    </div>
  );
}
