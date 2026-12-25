"use client";

import { useEffect, useState } from "react";
import Shell, { useMe } from "@/components/Shell";
import { PageTop } from "@/components/PageTop";
import { HowItWorks } from "@/components/HowItWorks";
import Link from "next/link";
import { api, SHARE_STATUS, ShareLink } from "@/lib/api";
import { longDate } from "@/lib/format";

type CoachRow = { id: number; name: string; email: string; role: string };

function TeamPage() {
  const me = useMe();
  const [coaches, setCoaches] = useState<CoachRow[]>([]);
  const [f, setF] = useState({ name: "", email: "", password: "", role: "assistant" });
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const load = () => api<CoachRow[]>("/auth/coaches").then(setCoaches);
  useEffect(() => { load(); }, []);
  const isHead = me?.role === "head";
  const [share, setShare] = useState(me?.share_for_models ?? true);
  const [shareMsg, setShareMsg] = useState("");
  const [shareError, setShareError] = useState("");
  const [shareSaving, setShareSaving] = useState(false);
  async function toggleShare(value: boolean) {
    setShareMsg(""); setShareError(""); setShareSaving(true);
    try {
      const r = await api<{ share_for_models: boolean }>("/auth/team", { method: "PATCH", json: { share_for_models: value } });
      setShare(r.share_for_models);
      setShareMsg(r.share_for_models
        ? "Saved. Your team's data will be included in model updates."
        : "Saved. Your team's data will be left out of future model updates.");
    } catch (err) { setShareError((err as Error).message); } finally { setShareSaving(false); }
  }

  async function add(e: React.FormEvent) {
    e.preventDefault(); setError(""); setMsg("");
    try {
      await api("/auth/coaches", { method: "POST", json: f });
      setMsg(`Added ${f.name}. Give them the temporary password directly. They'll choose their own when they log in.`);
      setF({ name: "", email: "", password: "", role: "assistant" });
      load();
    } catch (err) { setError((err as Error).message); }
  }
  const [resetting, setResetting] = useState<CoachRow | null>(null);
  const [temp, setTemp] = useState("");
  const [resetMsg, setResetMsg] = useState("");
  const [resetError, setResetError] = useState("");
  const [saving, setSaving] = useState(false);
  function openReset(c: CoachRow) { setResetting(c); setTemp(""); setResetMsg(""); setResetError(""); }
  async function reset(e: React.FormEvent) {
    e.preventDefault(); setResetError("");
    if (!resetting) return;
    setSaving(true);
    try {
      await api(`/auth/coaches/${resetting.id}/password`, { method: "PUT", json: { password: temp } });
      setResetMsg(`${resetting.name} has a new temporary password. Give it to them directly. They'll choose their own when they log in.`);
      setResetting(null);
    } catch (err) { setResetError((err as Error).message); } finally { setSaving(false); }
  }
  async function remove(c: CoachRow) {
    if (!window.confirm(`Remove ${c.name} from the team? Their account is deleted. Everything they logged stays.`)) return;
    await api(`/auth/coaches/${c.id}`, { method: "DELETE" });
    if (resetting?.id === c.id) setResetting(null);
    load();
  }

  return (
    <div className="stack">
      <PageTop title="Team Settings" sub="Coaches, shared reports and privacy." />
      <div className="panel">
        <h2>Coaches</h2>
        <div className="table-scroll"><table>
          <thead><tr><th>Name</th><th className="hide-mobile">Email</th><th>Role</th><th></th></tr></thead>
          <tbody>
            {coaches.map((c) => (
              <tr key={c.id}><td>{c.name}<div className="show-mobile small muted wrap">{c.email}</div></td><td className="hide-mobile">{c.email}</td><td>{c.role === "head" ? "Head Coach" : "Assistant Coach"}</td>
                <td><div className="coach-actions">
                  {c.id === me?.coach_id
                    ? <Link href="/account" className="small">Change Password</Link>
                    : isHead && <>
                      <button className="link small" onClick={() => openReset(c)}>Reset Password</button>
                      <button className="link small" onClick={() => remove(c)}>Remove</button>
                    </>}
                </div></td></tr>
            ))}
          </tbody>
        </table></div>
        {resetting && (
          <form onSubmit={reset} style={{ marginTop: 16 }}>
            <h2>Reset {resetting.name}&apos;s Password</h2>
            <p className="small muted">This logs them out everywhere. Use at least 10 characters. They&apos;ll choose their own the next time they log in.</p>
            <div className="form">
              <label>Temporary Password
                <input value={temp} onChange={(e) => setTemp(e.target.value)} minLength={10} maxLength={200} required autoFocus autoComplete="off" /></label>
              <button disabled={saving}>Reset Password</button>
              <button type="button" className="secondary" onClick={() => setResetting(null)}>Cancel</button>
            </div>
            {resetError && <p className="err">{resetError}</p>}
          </form>
        )}
        {resetMsg && <p className="ok" role="status">{resetMsg}</p>}
      </div>
      {isHead && (
        <form className="panel" onSubmit={add}>
          <h2>Add a Coach</h2>
          <div className="form">
            <label>Name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required /></label>
            <label>Email<input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required /></label>
            <label>Temporary Password<input value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} minLength={10} required /></label>
            <label>Role<select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="assistant">Assistant Coach</option><option value="head">Head Coach</option></select></label>
            <button>Add Coach</button>
          </div>
          {msg && <p className="ok">{msg}</p>}
          {error && <p className="err">{error}</p>}
        </form>
      )}
      {me?.founding_until && (
        <div className="panel">
          <h2>Founding Team</h2>
          <p className="small muted" style={{ margin: 0 }}>Your team is one of the first on Gressen. It&apos;s free until {longDate(me.founding_until)}.</p>
        </div>
      )}
      <SharedReports />
      <div className="panel">
        <h2>Student Privacy</h2>
        <p className="small muted" style={{ margin: 0 }}>
          Only coaches on this team can see its roster and athlete pages. Athletes don&apos;t log in.
        </p>
        <HowItWorks>
        <p style={{ margin: "0 0 8px" }}>
          Gressen stores each athlete&apos;s name, Boys/Girls, grad year, event group, and the races, workouts, and mileage that coaches log.
          Coaches can also add a team athlete ID and notes. Gressen doesn&apos;t ask for birthdates, contact details, or school IDs.
        </p>
        <p style={{ margin: "0 0 8px" }}>
          If a family asks for an athlete&apos;s data or wants it removed, open the athlete&apos;s page, choose Edit Athlete, and use
          &ldquo;Download All Data&rdquo; or &ldquo;Delete Athlete.&rdquo;
          If your school asks for the whole team, a head coach can use Team Data below.
        </p>
        <p style={{ margin: 0 }}>
          A shared athlete report shows only what the coach chose to include. Its link stops working when it expires or when a coach turns it
          off, and the page tells search engines not to list it.
        </p>
        </HowItWorks>
      </div>
      <div className="panel">
        <h2>Better Predictions for Everyone</h2>
        <p className="small muted" style={{ margin: 0 }}>
          Every team&apos;s races and workouts, with names removed, are included by default to improve Gressen&apos;s predictions. New
          results are picked up every night.
          A head coach can turn this off for their team.
        </p>
        <HowItWorks>
          Names, athlete IDs, notes, meet names, and team names are removed first. What stays is each time and its date, workout
          details, Boys/Girls, and grad year, with a code in place of each athlete and team. Other teams never see your roster or your athletes. If you turn this off, what
          your coaches add here is left out by the next morning. An update is kept only if it passes an accuracy check.
        </HowItWorks>
        {isHead ? (
          <label className="check" style={{ marginTop: 12 }}>
            <input type="checkbox" checked={share} disabled={shareSaving} onChange={(e) => toggleShare(e.target.checked)} />
            Include This Team&apos;s Data in Model Training
          </label>
        ) : (
          <p className="small" style={{ margin: "12px 0 0" }}>This team&apos;s data is {share ? "included" : "not included"}.</p>
        )}
        <ModelStatus />
        {shareMsg && <p className="ok" role="status">{shareMsg}</p>}
        {shareError && <p className="err">{shareError}</p>}
      </div>
      {isHead && me && <TeamData team={me.team_name} share={share} />}
    </div>
  );
}

/** Head coaches: download everything about the team, or delete it. */
function TeamData({ team, share }: { team: string; share: boolean }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [f, setF] = useState({ team_name: "", password: "" });
  const [deleteError, setDeleteError] = useState("");

  async function download() {
    setError(""); setBusy(true);
    try {
      const res = await fetch("/api/team/export", { credentials: "same-origin" });
      if (!res.ok) throw new Error();
      const url = URL.createObjectURL(await res.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = res.headers.get("content-disposition")?.match(/filename="(.+)"/)?.[1] ?? "Gressen-team-data.zip";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch { setError("The download didn't work. Please try again."); } finally { setBusy(false); }
  }
  async function remove(e: React.FormEvent) {
    e.preventDefault(); setDeleteError(""); setBusy(true);
    try {
      await api("/team/delete", { method: "POST", json: f });
      window.location.href = "/welcome";
    } catch (err) { setDeleteError((err as Error).message); setBusy(false); }
  }
  function close() { setDeleting(false); setF({ team_name: "", password: "" }); setDeleteError(""); }

  return (
    <div className="panel">
      <h2>Team Data</h2>
      <p className="small muted" style={{ margin: 0 }}>
        Download everything stored about {team} as spreadsheets, or delete the team for good.
      </p>
      <div className="row" style={{ marginTop: 14 }}>
        <button type="button" className="secondary" onClick={download} disabled={busy}>Download Team Data</button>
        {!deleting && <button type="button" className="danger" onClick={() => setDeleting(true)}>Delete Team</button>}
      </div>
      {error && <p className="err" role="alert">{error}</p>}
      {deleting && (
        <form onSubmit={remove} style={{ marginTop: 20 }}>
          <h2>Delete {team}?</h2>
          <p className="small muted">
            This deletes every athlete, race, workout, prediction, meet and report link, and every coach&apos;s account,
            including yours. It can&apos;t be undone, so download the team data first if anyone may need it.
            {share && <> What Gressen already learned from the team stays in its predictions, as combined totals with no
            names or individual results.</>}
          </p>
          <div className="form">
            <label>Type the Team Name<input value={f.team_name} onChange={(e) => setF({ ...f, team_name: e.target.value })}
              placeholder={team} required autoFocus autoComplete="off" /></label>
            <label>Your Password<input type="password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })}
              required autoComplete="current-password" /></label>
            <button className="danger" disabled={busy}>Delete for Good</button>
            <button type="button" className="secondary" onClick={close}>Cancel</button>
          </div>
          {deleteError && <p className="err" role="alert">{deleteError}</p>}
        </form>
      )}
    </div>
  );
}

type Learned = { checked_at: string | null; updated_at: string | null; races: number; workouts: Record<string, { races: number; needed: number; used: boolean }> };

/** When the models last looked at new results, and how close workouts are to setting their own weight. */
function ModelStatus() {
  const [s, setS] = useState<Learned | null>(null);
  useEffect(() => { api<Learned>("/models/status").then(setS).catch(() => {}); }, []);
  if (!s?.checked_at) return null;
  const waiting = Object.entries(s.workouts).filter(([, w]) => w.races < w.needed);
  return (
    <div className="small muted" style={{ marginTop: 12 }}>
      <p style={{ margin: 0 }}>Last checked {longDate(s.checked_at)}. {s.races.toLocaleString("en-US")} new {s.races === 1 ? "race" : "races"} learned from so far.</p>
      {waiting.length > 0 && (
        <p style={{ margin: "4px 0 0" }}>
          After {waiting[0][1].needed} races that follow a logged workout, Gressen learns how much workouts should count. So
          far: {waiting.map(([e, w]) => `${e} ${w.races}`).join(", ")}.
        </p>
      )}
    </div>
  );
}

function SharedReports() {
  const [links, setLinks] = useState<ShareLink[] | null>(null);
  const load = () => api<ShareLink[]>("/shares").then(setLinks);
  useEffect(() => { load(); }, []);
  if (!links) return null;
  const on = links.filter((l) => l.status === "on");

  async function turnOff(l: ShareLink) {
    if (!window.confirm(`Turn off ${l.athlete_name}'s report link? Anyone who has it will no longer be able to open it.`)) return;
    await api(`/shares/${l.id}`, { method: "DELETE" });
    load();
  }
  async function turnOffAll() {
    if (!window.confirm(`${on.length === 1 ? "Turn off the 1 shared report link" : `Turn off all ${on.length} shared report links`}? Nobody will be able to open ${on.length === 1 ? "it" : "them"}. Coaches can create new links later.`)) return;
    await api("/shares/turn-off-all", { method: "POST" });
    load();
  }

  return (
    <div className="panel">
      <div className="row between">
        <h2 style={{ margin: 0 }}>Shared Athlete Reports</h2>
        {on.length > 0 && <button className="danger" onClick={turnOffAll}>Turn Off All ({on.length})</button>}
      </div>
      {links.length === 0 ? (
        <p className="muted small" style={{ marginBottom: 0 }}>No report links yet. To create one, open an athlete&apos;s page and choose Share Report.</p>
      ) : (
        <div className="table-scroll"><table style={{ marginTop: 10 }}>
          <thead><tr><th>Athlete</th><th className="hide-mobile">For</th><th className="hide-mobile">Created</th><th>Expires</th><th className="num">Views</th><th className="hide-mobile">Status</th><th></th></tr></thead>
          <tbody>
            {links.map((l) => (
              <tr key={l.id} className={l.status === "on" ? undefined : "dim"}>
                <td><Link href={`/athletes/${l.athlete_id}/report`}>{l.athlete_name}</Link>
                  <div className="show-mobile small muted">{[l.label, SHARE_STATUS[l.status]].filter(Boolean).join(" · ")}</div></td>
                <td className="small hide-mobile">{l.label ?? ""}</td>
                <td className="small nowrap hide-mobile">{l.created_at ? longDate(l.created_at) : ""}{l.created_by ? ` · ${l.created_by}` : ""}</td>
                <td className="small nowrap">{l.expires_at ? longDate(l.expires_at) : ""}</td>
                <td className="num">{l.views}</td>
                <td className="small nowrap hide-mobile">{SHARE_STATUS[l.status]}</td>
                <td className="nowrap">{l.status === "on" && <button className="link small" onClick={() => turnOff(l)}>Turn Off</button>}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </div>
  );
}

export default function Page() {
  return <Shell><TeamPage /></Shell>;
}
