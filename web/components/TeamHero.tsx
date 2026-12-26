"use client";

import { useEffect, useRef, useState } from "react";
import { FoundingToken } from "@/components/Brand";
import { initials, useMe } from "@/components/Shell";
import { TRENDS_START } from "@/components/Trend";
import { api, TeamHome, TeamProfile } from "@/lib/api";
import { longDate } from "@/lib/format";
import { ImageKind, imageUrl, prepareImage } from "@/lib/images";

type Stats = TeamHome["stats"];

export type BannerView = { x: number; y: number; zoom: number };

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const viewOf = (t: TeamProfile): BannerView => ({ x: t.banner_x ?? 50, y: t.banner_position ?? 50, zoom: t.banner_zoom ?? 1 });

/** Focal point stays put at every screen width: object-position and the zoom's origin are the same point. */
export function bannerStyle(v: BannerView): React.CSSProperties {
  return { objectPosition: `${v.x}% ${v.y}%`, transform: `scale(${v.zoom})`, transformOrigin: `${v.x}% ${v.y}%` };
}

/**
 * Top of Home: the team on its color, This Week (top), then the season's numbers. The next
 * meet sits beside the team's name, or in a strip under it when there's a banner photo there.
 */
export function TeamHero({ team, stats, seasonLabel, statsHead, meet, top, onChange }: {
  team: TeamProfile; stats: Stats; seasonLabel: string; statsHead: React.ReactNode; meet: React.ReactNode; top: React.ReactNode; onChange: (t: TeamProfile) => void;
}) {
  const me = useMe();
  const [editing, setEditing] = useState(false);
  const [view, setView] = useState<BannerView>(viewOf(team));
  const banner = useRef<HTMLDivElement>(null);
  const img = useRef<HTMLImageElement>(null);
  const drag = useRef<{ px: number; py: number; start: BannerView } | null>(null);
  const shown = editing ? view : viewOf(team);
  const canDrag = editing && team.has_banner;

  // Saved a moment after the coach stops dragging or zooming.
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [viewSaved, setViewSaved] = useState<"" | "saving" | "saved">("");
  function changeView(v: BannerView, save = true) {
    setView(v);
    if (!save) return;
    if (saveTimer.current) clearTimeout(saveTimer.current);
    setViewSaved("saving");
    saveTimer.current = setTimeout(async () => {
      try {
        const p = await api<Omit<TeamProfile, "name">>("/team/profile", {
          method: "PATCH", json: { banner_x: round(v.x), banner_position: round(v.y), banner_zoom: round(v.zoom) },
        });
        onChange({ ...team, ...p, version: team.version });
        setViewSaved("saved");
      } catch { setViewSaved(""); }
    }, 500);
  }
  useEffect(() => () => { if (saveTimer.current) clearTimeout(saveTimer.current); }, []);

  function onDown(e: React.PointerEvent) {
    if (!canDrag || (e.target as HTMLElement).closest("button")) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current = { px: e.clientX, py: e.clientY, start: view };
  }
  function onMove(e: React.PointerEvent) {
    const d = drag.current, el = banner.current, im = img.current;
    if (!d || !el || !im || !im.naturalWidth) return;
    // How far the photo's edge moves per 1% of focal point: (frame - zoomed photo) / 100.
    const cw = el.clientWidth, ch = el.clientHeight;
    const cover = Math.max(cw / im.naturalWidth, ch / im.naturalHeight);
    const spanX = cw - im.naturalWidth * cover * d.start.zoom;
    const spanY = ch - im.naturalHeight * cover * d.start.zoom;
    const x = spanX < -0.5 ? clamp(d.start.x + ((e.clientX - d.px) * 100) / spanX, 0, 100) : d.start.x;
    const y = spanY < -0.5 ? clamp(d.start.y + ((e.clientY - d.py) * 100) / spanY, 0, 100) : d.start.y;
    changeView({ ...d.start, x, y }, false);
  }
  function onUp() {
    if (!drag.current) return;
    drag.current = null;
    changeView(view);
  }

  function toggle() {
    if (!editing) setView(viewOf(team));
    setViewSaved("");
    setEditing(!editing);
  }

  return (
    <>
      <header className={`page-top team${team.has_banner ? " photo" : ""}${canDrag ? " adjusting" : ""}`}>
        {team.has_banner && (
          <div ref={banner} className="hero-photo" onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img ref={img} src={imageUrl("banner", team.version)} alt="" draggable={false} style={bannerStyle(shown)} />
            {canDrag && <span className="hero-hint">Drag to Move the Photo</span>}
          </div>
        )}
        <div className="top-name">
          <div className="hero-logo">
            {team.has_logo
              // eslint-disable-next-line @next/next/no-img-element
              ? <img src={imageUrl("logo", team.version)} alt={`${team.name} logo`} />
              : <span aria-hidden>{initials(team.name)}</span>}
          </div>
          <div>
            <h1 className={team.name.length > 20 ? "long" : undefined}>{team.name}</h1>
            <div className="top-sub">
              {[team.tagline, team.location].filter(Boolean).join(" · ") || "Add a tagline and your banner photo with Edit Team Page."}
            </div>
            {me?.founding && <FoundingToken until={me.founding_until ? longDate(me.founding_until) : undefined} />}
          </div>
        </div>
        {!team.has_banner && <div className="top-meet">{meet}</div>}
        <button className="hero-edit secondary" onClick={toggle}>{editing ? "Done" : "Edit Team Page"}</button>
      </header>
      {editing && <Editor team={team} view={view} viewSaved={viewSaved} changeView={changeView}
        onChange={(t) => { onChange(t); setView(viewOf(t)); }} />}
      {team.has_banner && meet && <div className="next-meet meet-strip">{meet}</div>}
      {top}
      <section className="panel">
        {statsHead}
        <div className="hero-stats">
          <Stat label="Athletes" value={stats.athletes} />
          <Stat label="Racing" value={stats.racing} hint={seasonLabel} wide />
          <Stat label="Races" value={stats.races} hint={seasonLabel} />
          <Stat label="New PRs" value={stats.recent_prs} hint="Last 30 days of racing" />
          {stats.improving + stats.flat + stats.declining === 0 ? <p className="muted small no-trends">{TRENDS_START}</p> : <>
            <Stat label="Improving" value={stats.improving} tone="good" />
            <Stat label="Flat" value={stats.flat} tone="warn" />
            <Stat label="Declining" value={stats.declining} tone="bad" />
          </>}
        </div>
      </section>
    </>
  );
}

const round = (n: number) => Math.round(n * 100) / 100;

/** wide: left out on phones, where the counts are three across. */
function Stat({ label, value, hint, tone, wide }: { label: string; value: number; hint?: string; tone?: "good" | "warn" | "bad"; wide?: boolean }) {
  return (
    <div className={`stat${wide ? " hide-mobile" : ""}`} title={hint}>
      <div className={`stat-value${tone ? ` ${tone}` : ""}`}>{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

function Editor({ team, view, viewSaved, changeView, onChange }: {
  team: TeamProfile; view: BannerView; viewSaved: string; changeView: (v: BannerView) => void; onChange: (t: TeamProfile) => void;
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
        method: "PATCH", json: { tagline: f.tagline, location: f.location },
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
    <form className="panel hero-editor" onSubmit={save}>
      <div className="editor-images">
        <div>
          <div className="editor-label">Banner Photo</div>
          <div className="muted small">A wide photo works best (at least 1600 × 500). It shows to the right of your team&apos;s name. Shown to your coaches only.</div>
          <div className="row" style={{ marginTop: 8 }}>
            <button type="button" className="secondary" disabled={!!busy} onClick={() => bannerInput.current?.click()}>
              {busy === "banner" ? "Uploading…" : team.has_banner ? "Replace Banner" : "Upload Banner"}
            </button>
            {team.has_banner && <button type="button" className="ghost" disabled={!!busy} onClick={() => remove("banner")}>Remove</button>}
            <input ref={bannerInput} type="file" accept="image/png,image/jpeg,image/webp" hidden
              onChange={(e) => upload("banner", e.target.files?.[0])} />
          </div>
          {team.has_banner && (
            <div className="banner-zoom">
              <label htmlFor="banner-zoom">Zoom</label>
              <div className="row" style={{ flexWrap: "nowrap", gap: 8 }}>
                <button type="button" className="ghost zoom-step" aria-label="Zoom out"
                  onClick={() => changeView({ ...view, zoom: Math.max(1, round(view.zoom - 0.1)) })}>−</button>
                <input id="banner-zoom" type="range" min={1} max={3} step={0.01} value={view.zoom}
                  onChange={(e) => changeView({ ...view, zoom: Number(e.target.value) })} />
                <button type="button" className="ghost zoom-step" aria-label="Zoom in"
                  onClick={() => changeView({ ...view, zoom: Math.min(3, round(view.zoom + 0.1)) })}>+</button>
                <span className="muted small nowrap" style={{ minWidth: 40 }}>{Math.round(view.zoom * 100)}%</span>
              </div>
              <div className="muted small">
                Drag the photo in the banner to choose what shows.{" "}
                <button type="button" className="link small" onClick={() => changeView({ x: 50, y: 50, zoom: 1 })}>Reset</button>
                {viewSaved && <span style={{ marginLeft: 8 }}>{viewSaved === "saving" ? "Saving…" : "Saved"}</span>}
              </div>
            </div>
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
