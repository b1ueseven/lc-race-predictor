"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { PageTop } from "@/components/PageTop";
import Shell from "@/components/Shell";
import { AthleteReport } from "@/components/AthleteReport";
import { api, Report, ReportOptions, ShareLink, SHARE_STATUS, shareUrl } from "@/lib/api";
import { longDate } from "@/lib/format";

const EXPIRY = [{ days: 7, label: "1 Week" }, { days: 30, label: "30 Days" }, { days: 90, label: "90 Days" }, { days: 365, label: "1 Year" }];

function ReportPage() {
  const { id } = useParams<{ id: string }>();
  const [opts, setOpts] = useState<ReportOptions>({ name: "initial", meets: true, projections: false, opportunity: false });
  const [note, setNote] = useState("");
  const [report, setReport] = useState<Report | null>(null);
  const [links, setLinks] = useState<ShareLink[]>([]);
  const [label, setLabel] = useState("");
  const [days, setDays] = useState(30);
  const [made, setMade] = useState<ShareLink | null>(null);
  const [copied, setCopied] = useState<number | null>(null);
  const [settings, setSettings] = useState(false); // phones: folded so the report shows first
  const [error, setError] = useState("");

  const load = useCallback(() => {
    const q = new URLSearchParams({ name: opts.name, meets: String(opts.meets), projections: String(opts.projections), opportunity: String(opts.opportunity) });
    api<Report>(`/athletes/${id}/report?${q}`).then(setReport).catch((e) => setError(e.message));
  }, [id, opts]);
  const loadLinks = useCallback(() => api<ShareLink[]>(`/athletes/${id}/shares`).then(setLinks).catch((e) => setError(e.message)), [id]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { loadLinks(); }, [loadLinks]);

  async function create() {
    setError("");
    try {
      const l = await api<ShareLink>(`/athletes/${id}/shares`, { method: "POST", json: { label, days, note, options: opts } });
      setMade(l);
      setLabel("");
      loadLinks();
    } catch (e) { setError((e as Error).message); }
  }
  async function turnOff(l: ShareLink) {
    if (!window.confirm(`Turn off this link${l.label ? ` (${l.label})` : ""}? Anyone who has it will no longer be able to open the report.`)) return;
    await api(`/shares/${l.id}`, { method: "DELETE" });
    if (made?.id === l.id) setMade(null);
    loadLinks();
  }
  async function copy(l: ShareLink) {
    try { await navigator.clipboard.writeText(shareUrl(l)); setCopied(l.id); setTimeout(() => setCopied(null), 1800); }
    catch { window.prompt("Copy this link:", shareUrl(l)); }
  }

  if (error && !report) return <LoadError error={error} />;
  if (!report) return <div className="muted">Loading…</div>;
  const set = (patch: Partial<ReportOptions>) => setOpts({ ...opts, ...patch });
  const active = links.filter((l) => l.status === "on");
  const past = links.filter((l) => l.status !== "on");

  return (
    <div className="stack">
      <PageTop back={<Link prefetch={false} href={`/athletes/${id}`}>← Back to Athlete</Link>} title="Athlete Report"
        sub="A one-page summary to print, save as a PDF, or share by link with the athlete, family or college coaches.">
        <button onClick={() => window.print()}>Print / Save PDF</button>
      </PageTop>

      <div className="report-layout">
        <div className="panel report-controls no-print">
          <button type="button" className="collapse-head show-mobile" aria-expanded={settings} onClick={() => setSettings(!settings)}>
            <h2 style={{ margin: 0 }}>Options and Sharing</h2>
            <span className="muted small">{active.length > 0 && `${active.length} ${active.length === 1 ? "Link" : "Links"} On`}</span>
            <span className="chevron" aria-hidden />
          </button>
          <div className={`stack${settings ? " settings-open" : " hide-mobile"}`}>
            <div>
              <h2>What to Show</h2>
              <div className="stack" style={{ gap: 8 }}>
                <label>Name
                  <select value={opts.name} onChange={(e) => set({ name: e.target.value as ReportOptions["name"] })}>
                    <option value="initial">First Name and Last Initial</option>
                    <option value="full">Full Name</option>
                  </select>
                </label>
                <p className="muted small" style={{ margin: 0 }}>College coaches need the full name. For most others the initial is enough.</p>
                <label className="check"><input type="checkbox" checked={opts.meets} onChange={(e) => set({ meets: e.target.checked })} />Meet Names</label>
                <label className="check"><input type="checkbox" checked={opts.projections} onChange={(e) => set({ projections: e.target.checked })} />Predicted Times</label>
                {opts.projections && <p className="muted small" style={{ margin: 0 }}>These are estimates of today&apos;s fitness, so they can be slower than a PR. Check them before you share.</p>}
                <label className="check"><input type="checkbox" checked={opts.opportunity} onChange={(e) => set({ opportunity: e.target.checked })} />Furthest Behind Other Events</label>
                <label>Note from the Coach (Optional)
                  <textarea rows={4} maxLength={600} value={note} onChange={(e) => setNote(e.target.value)}
                    placeholder="e.g. Team captain, 4x400 anchor, ran a PR at State." />
                </label>
              </div>
              <p className="muted small" style={{ margin: "8px 0 0" }}>Never shown: athlete ID, notes, workouts, mileage and your own predictions.</p>
            </div>

            <hr style={{ margin: "4px 0" }} />
            <div>
              <h2>Share by Link</h2>
              <p className="muted small" style={{ marginTop: 0 }}>Anyone with the link can view this report without logging in. Turn it off any time.</p>
              <div className="stack" style={{ gap: 8 }}>
                <label>Who It&apos;s For (Optional)<input value={label} maxLength={100} onChange={(e) => setLabel(e.target.value)} placeholder="Family, College coaches" /></label>
                <label>Link Works For
                  <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
                    {EXPIRY.map((x) => <option key={x.days} value={x.days}>{x.label}</option>)}
                  </select>
                </label>
                <button onClick={create}>Create Link</button>
                {error && <div className="err">{error}</div>}
                {made && made.status === "on" && (
                  <div className="stack" style={{ gap: 6 }}>
                    <div className="ok small">Link ready. It shows the report as set above.</div>
                    <div className="share-url">
                      <input readOnly value={shareUrl(made)} onFocus={(e) => e.target.select()} aria-label="Share link" />
                      <button className="secondary" onClick={() => copy(made)}>{copied === made.id ? "Copied" : "Copy"}</button>
                    </div>
                  </div>
                )}
              </div>
            </div>

            {links.length > 0 && (
              <div>
                <h2>Links for This Athlete</h2>
                {active.length === 0 && <p className="muted small" style={{ margin: 0 }}>No links are on.</p>}
                <ul className="cards">
                  {[...active, ...past].map((l) => (
                    <li key={l.id} style={{ padding: "8px 0" }}>
                      <div className="row between">
                        <b className="small">{l.label ?? "Link"}</b>
                        <span className={`badge${l.status === "on" ? "" : " grey"}`}>{SHARE_STATUS[l.status]}</span>
                      </div>
                      <div className="muted small">
                        {l.created_at && `Made ${longDate(l.created_at)}`}{l.created_by ? ` by ${l.created_by}` : ""}
                        {l.status === "on" && l.expires_at && ` · Until ${longDate(l.expires_at)}`}
                        {` · ${l.views} ${l.views === 1 ? "view" : "views"}`}
                      </div>
                      {l.status === "on" && (
                        <div className="row" style={{ marginTop: 4 }}>
                          <button className="link small" onClick={() => copy(l)}>{copied === l.id ? "Copied" : "Copy Link"}</button>
                          <button className="link small" style={{ color: "var(--bad)" }} onClick={() => turnOff(l)}>Turn Off</button>
                        </div>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>

        <AthleteReport r={{ ...report, note: note.trim() || null }} />
      </div>
    </div>
  );
}

export default function Page() {
  return <Shell><ReportPage /></Shell>;
}
