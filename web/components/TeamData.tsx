"use client";

import { useState } from "react";
import { api } from "@/lib/api";

/** Head coaches: download everything about the team, or delete it. */
export function TeamData({ team, share }: { team: string; share: boolean }) {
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
