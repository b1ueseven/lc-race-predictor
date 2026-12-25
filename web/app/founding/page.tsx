"use client";

import { useEffect, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { PageTop } from "@/components/PageTop";
import Shell from "@/components/Shell";
import { api } from "@/lib/api";
import { longDate } from "@/lib/format";
import { freeLength, FoundingRequest, FoundingView } from "@/lib/founding";

const linkFor = (r: FoundingRequest) => `${window.location.origin}/join#${r.token}`;

/** The set-up link as an email in the owner's own mail app, for when Gressen didn't send it. */
function mailTo(r: FoundingRequest) {
  const body = `Hi ${r.name},\n\nYour founding team spot is ready. Set up your team here:\n\n${linkFor(r)}\n\n`
    + `Founding teams use Gressen free for ${freeLength(r.free_months ?? 0)}. The link is only for you, and it works once.\n`;
  return `mailto:${encodeURIComponent(r.email)}?subject=${encodeURIComponent("Your Gressen spot is ready")}&body=${encodeURIComponent(body)}`;
}

/** The owner's page: who asked for a founding team spot, who has one, and the offer itself. */
function Founding() {
  const [view, setView] = useState<FoundingView | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState<number | null>(null);
  useEffect(() => { api<FoundingView>("/founding").then(setView).catch((e) => setError(e.message)); }, []);

  async function act(path: string, method: string, json?: unknown) {
    setBusy(true); setError("");
    try { setView(await api<FoundingView>(path, { method, json })); return true; }
    catch (err) { setError((err as Error).message); return false; } finally { setBusy(false); }
  }
  async function copy(r: FoundingRequest) {
    try { await navigator.clipboard.writeText(linkFor(r)); setCopied(r.id); setTimeout(() => setCopied(null), 1800); }
    catch { window.prompt("Copy this link:", linkFor(r)); }
  }
  function drop(r: FoundingRequest) {
    if (window.confirm(r.token ? `Take back ${r.team_name}'s spot? Their set-up link will stop working.`
      : `Decline ${r.team_name}? This deletes the request. They aren't told.`)) act(`/founding/requests/${r.id}`, "DELETE");
  }

  if (!view) return error ? <LoadError error={error} /> : <div className="muted">Loading…</div>;
  const full = view.taken >= view.spots;
  return (
    <div className="stack">
      <PageTop title="Founding Teams" sub={`${view.taken} of ${view.spots} spots taken`} />
      {error && <div className="err" role="alert">{error}</div>}

      <div className="panel">
        <h2>{full && view.open ? "Waitlist" : "Requests"}</h2>
        <p className="small muted" style={{ margin: 0 }}>
          {!view.open ? "Requests are off, so new teams need your invite code. Turn them on under Offer below."
            : full ? "Every spot is taken. To approve more teams, add spots under Offer below."
            : "Approving holds a spot and makes the coach's set-up link."}
        </p>
        {view.waiting.length === 0 && view.open && <p style={{ margin: "12px 0 0" }}>Nobody is waiting.</p>}
        <ul className="home-list founding-list">
          {view.waiting.map((r) => (
            <li key={r.id}>
              <Who r={r} note={r.has_account ? "This email already has an account, so it can't start another team." : `Asked ${longDate(r.created_at)}`} />
              <div className="row">
                <button type="button" disabled={busy || full || r.has_account} onClick={() => act(`/founding/requests/${r.id}/approve`, "POST")}>Approve</button>
                <button type="button" className="secondary" disabled={busy} onClick={() => drop(r)}>Decline</button>
              </div>
            </li>
          ))}
        </ul>
      </div>

      {view.approved.length > 0 && (
        <div className="panel">
          <h2>Approved, Not Set Up Yet</h2>
          <ul className="home-list founding-list">
            {view.approved.map((r) => (
              <li key={r.id}>
                <Who r={r} note={r.emailed ? "Set-up link emailed" : "Send them their set-up link"} />
                <div className="row">
                  {!r.emailed && <a href={mailTo(r)}><button type="button" tabIndex={-1}>Email Link</button></a>}
                  <button type="button" className="secondary" onClick={() => copy(r)}>{copied === r.id ? "Copied" : "Copy Link"}</button>
                  <button type="button" className="secondary" disabled={busy} onClick={() => drop(r)}>Take Back</button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {view.teams.length > 0 && (
        <div className="panel">
          <h2>Teams</h2>
          <div className="table-scroll"><table>
            <thead><tr><th>Team</th><th className="hide-mobile">Head Coach</th><th className="hide-mobile">Started</th><th>Free Until</th></tr></thead>
            <tbody>
              {view.teams.map((t) => (
                <tr key={t.team_id}>
                  <td className="lead">{t.name}<div className="show-mobile small muted">{t.coach}</div></td>
                  <td className="hide-mobile">{t.coach}</td>
                  <td className="nowrap hide-mobile">{longDate(t.started_on)}</td>
                  <td className="nowrap">{longDate(t.free_until)}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
        </div>
      )}

      <Offer view={view} busy={busy} save={(json) => act("/founding", "PATCH", json)} />
    </div>
  );
}

function Who({ r, note }: { r: FoundingRequest; note: string }) {
  return (
    <div className="founding-who">
      <b>{r.team_name}</b>
      <span className="wrap">{r.name} · {r.email}</span>
      <span className="muted small">{note}</span>
    </div>
  );
}

function Offer({ view, busy, save }: { view: FoundingView; busy: boolean; save: (json: unknown) => Promise<boolean> }) {
  const [spots, setSpots] = useState(String(view.spots));
  const [months, setMonths] = useState(String(view.free_months));
  const [saved, setSaved] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setSaved(false);
    setSaved(await save({ spots: Number(spots), free_months: Number(months) }));
  }
  function toggle() {
    if (!view.open && !window.confirm("Turn on requests? Coaches can then ask for a spot, and the invite code stops working.")) return;
    save({ open: !view.open });
  }

  return (
    <div className="panel">
      <h2>Offer</h2>
      <p className="small" style={{ margin: 0 }}>
        {view.open ? "Requests are on. Coaches ask for a spot on the sign-up page, and the invite code doesn't work."
          : "Requests are off. New teams need your invite code."}
      </p>
      <div style={{ marginTop: 12 }}>
        <button type="button" className={view.open ? "secondary" : undefined} disabled={busy} onClick={toggle}>{view.open ? "Turn Off Requests" : "Turn On Requests"}</button>
      </div>
      <form className="form" onSubmit={submit} style={{ marginTop: 18 }}>
        <label>Spots<input type="number" min={0} max={1000} required value={spots} onChange={(e) => { setSpots(e.target.value); setSaved(false); }} /></label>
        <label>Free Months<input type="number" min={1} max={120} required value={months} onChange={(e) => { setMonths(e.target.value); setSaved(false); }} /></label>
        <button disabled={busy}>Save</button>
      </form>
      {saved && <p className="ok" role="status">Saved.</p>}
      <p className="small muted" style={{ margin: "12px 0 0" }}>
        A new length applies to coaches you approve from now on. Your own team and teams that used an invite code don&apos;t take a spot.
      </p>
    </div>
  );
}

export default function Page() {
  return <Shell><Founding /></Shell>;
}
