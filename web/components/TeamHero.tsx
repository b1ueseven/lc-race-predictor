"use client";

import { useRef, useState } from "react";
import { initials, useMe } from "@/components/Shell";
import { api, TeamHome, TeamProfile } from "@/lib/api";
import { ImageKind, imageUrl, prepareImage } from "@/lib/images";

type Stats = TeamHome["stats"];

export function TeamHero({ team, stats, seasonLabel, onChange }: {
  team: TeamProfile; stats: Stats; seasonLabel: string; onChange: (t: TeamProfile) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [position, setPosition] = useState(team.banner_position);
  const pos = editing ? position : team.banner_position;

  return (
    <section className="hero">
      <div className={`hero-banner${team.has_banner ? " has-photo" : ""}`}>
        {team.has_banner && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={imageUrl("banner", team.version)} alt="" style={{ objectPosition: `50% ${pos}%` }} />
        )}
        <button className="hero-edit secondary" onClick={() => setEditing(!editing)}>
          {editing ? "Done" : "Edit Team Page"}
        </button>
      </div>
      <div className="hero-body">
        <div className="hero-logo">
          {team.has_logo
            // eslint-disable-next-line @next/next/no-img-element
            ? <img src={imageUrl("logo", team.version)} alt={`${team.name} logo`} />
            : <span aria-hidden>{initials(team.name)}</span>}
        </div>
        <div className="hero-title">
          <h1>{team.name}</h1>
          <div className="muted">
            {[team.tagline, team.location].filter(Boolean).join(" · ") || "Add a tagline and your banner photo with Edit Team Page."}
          </div>
        </div>
      </div>
      <div className="hero-stats">
        <Stat label="Athletes" value={stats.athletes} />
        <Stat label="Racing" value={stats.racing} hint={seasonLabel} />
        <Stat label="Races" value={stats.races} hint={seasonLabel} />
        <Stat label="Improving" value={stats.improving} tone="good" />
        <Stat label="Flat" value={stats.flat} tone="warn" />
        <Stat label="New PRs" value={stats.recent_prs} hint="Last 30 days of racing" />
      </div>
      {editing && <Editor team={team} position={position} setPosition={setPosition} onChange={onChange} />}
    </section>
  );
}

function Stat({ label, value, hint, tone }: { label: string; value: number; hint?: string; tone?: "good" | "warn" }) {
  return (
    <div className="stat" title={hint}>
      <div className={`stat-value${tone ? ` ${tone}` : ""}`}>{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

function Editor({ team, position, setPosition, onChange }: {
  team: TeamProfile; position: number; setPosition: (n: number) => void; onChange: (t: TeamProfile) => void;
}) {
  const me = useMe();
  const [f, setF] = useState({ name: team.name, tagline: team.tagline ?? "", location: team.location ?? "" });
  const [busy, setBusy] = useState<string>("");
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const bannerInput = useRef<HTMLInputElement>(null);
  const logoInput = useRef<HTMLInputElement>(null);
  const isHead = me?.role === "head";

  async function upload(kind: ImageKind, file: File | undefined) {
    if (!file) return;
    setError(""); setMsg(""); setBusy(kind);
    try {
      const blob = await prepareImage(file, kind);
      const p = await api<Omit<TeamProfile, "name">>(`/team/images/${kind}`, {
        method: "PUT", body: blob, headers: { "Content-Type": blob.type },
      });
      onChange({ ...team, ...p });
      if (kind === "logo") window.dispatchEvent(new Event("team-logo"));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
      if (bannerInput.current) bannerInput.current.value = "";
      if (logoInput.current) logoInput.current.value = "";
    }
  }

  async function remove(kind: ImageKind) {
    setError(""); setMsg(""); setBusy(kind);
    try {
      const p = await api<Omit<TeamProfile, "name">>(`/team/images/${kind}`, { method: "DELETE" });
      onChange({ ...team, ...p });
      if (kind === "logo") window.dispatchEvent(new Event("team-logo"));
    } catch (e) {
      setError((e as Error).message);
    } finally { setBusy(""); }
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setError(""); setMsg(""); setBusy("save");
    try {
      const p = await api<Omit<TeamProfile, "name">>("/team/profile", {
        method: "PATCH", json: { tagline: f.tagline, location: f.location, banner_position: position },
      });
      let name = team.name;
      if (isHead && f.name.trim() && f.name.trim() !== team.name) {
        name = (await api<{ team_name: string }>("/auth/team", { method: "PATCH", json: { name: f.name.trim() } })).team_name;
        window.dispatchEvent(new Event("team-logo"));
      }
      onChange({ ...team, ...p, name });
      setMsg("Saved.");
    } catch (e) {
      setError((e as Error).message);
    } finally { setBusy(""); }
  }

  return (
    <form className="hero-editor" onSubmit={save}>
      <div className="editor-images">
        <div>
          <div className="editor-label">Banner Photo</div>
          <div className="muted small">A wide photo works best (at least 1600 × 500). Shown to your coaches only.</div>
          <div className="row" style={{ marginTop: 8 }}>
            <button type="button" className="secondary" disabled={!!busy} onClick={() => bannerInput.current?.click()}>
              {busy === "banner" ? "Uploading…" : team.has_banner ? "Replace Banner" : "Upload Banner"}
            </button>
            {team.has_banner && <button type="button" className="ghost" disabled={!!busy} onClick={() => remove("banner")}>Remove</button>}
            <input ref={bannerInput} type="file" accept="image/png,image/jpeg,image/webp" hidden
              onChange={(e) => upload("banner", e.target.files?.[0])} />
          </div>
          {team.has_banner && (
            <label style={{ marginTop: 12 }}>Banner Position
              <input type="range" min={0} max={100} value={position} onChange={(e) => setPosition(Number(e.target.value))} />
            </label>
          )}
        </div>
        <div>
          <div className="editor-label">Team Logo</div>
          <div className="muted small">Square works best. Also shown in the top bar.</div>
          <div className="row" style={{ marginTop: 8 }}>
            <button type="button" className="secondary" disabled={!!busy} onClick={() => logoInput.current?.click()}>
              {busy === "logo" ? "Uploading…" : team.has_logo ? "Replace Logo" : "Upload Logo"}
            </button>
            {team.has_logo && <button type="button" className="ghost" disabled={!!busy} onClick={() => remove("logo")}>Remove</button>}
            <input ref={logoInput} type="file" accept="image/png,image/jpeg,image/webp" hidden
              onChange={(e) => upload("logo", e.target.files?.[0])} />
          </div>
        </div>
      </div>
      <div className="form" style={{ marginTop: 16 }}>
        {isHead && <label className="wide">Team Name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} minLength={2} maxLength={200} /></label>}
        <label className="wide">Tagline<input value={f.tagline} maxLength={120} placeholder="Tigers Track & Field"
          onChange={(e) => setF({ ...f, tagline: e.target.value })} /></label>
        <label>Location<input value={f.location} maxLength={120} placeholder="Spokane, WA"
          onChange={(e) => setF({ ...f, location: e.target.value })} /></label>
        <button disabled={!!busy}>{busy === "save" ? "Saving…" : "Save"}</button>
      </div>
      {msg && <p className="ok" style={{ marginBottom: 0 }}>{msg}</p>}
      {error && <p className="err" style={{ marginBottom: 0 }}>{error}</p>}
    </form>
  );
}
