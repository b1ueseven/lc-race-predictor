"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import Shell from "@/components/Shell";
import { SeasonBar } from "@/components/Seasons";
import { api, Athlete, Summary, TeamSeasons } from "@/lib/api";
import { eventName, fmtTime, sexLabel } from "@/lib/format";

type Row = Athlete & { summary: Summary; season_bests: Record<string, number> };

function topBests(b: Record<string, number>) {
  return Object.entries(b ?? {}).slice(0, 3).map(([k, v]) => ({
    key: k, label: k.startsWith("xc:") ? `${eventName(k.slice(3))} XC` : eventName(k), value: v,
  }));
}

function keyPredictions(s: Summary) {
  if (!s) return [];
  const own = s.own.filter((e) => e in s.predictions);
  const events = own.length ? own : Object.keys(s.predictions);
  return events.slice(0, 3).map((e) => ({ event: e, value: s.predictions[e][0] }));
}

function Roster() {
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [seasons, setSeasons] = useState<TeamSeasons | null>(null);
  const [showInactive, setShowInactive] = useState(false);
  const [q, setQ] = useState("");
  const [sex, setSex] = useState("");
  const [group, setGroup] = useState("");
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ first_name: "", last_name: "", sex: "M", grad_year: "", event_group: "" });

  useEffect(() => { api<TeamSeasons>("/seasons").then(setSeasons).catch((e) => setError(e.message)); }, []);
  const seasonId = seasons?.current_season_id;
  useEffect(() => {
    if (!seasonId) return;
    api<Row[]>(`/athletes?include_inactive=${showInactive}&season_id=${seasonId}`).then(setRows).catch((e) => setError(e.message));
  }, [showInactive, seasonId]);
  const seasonLabel = seasons?.seasons.find((s) => s.id === seasonId)?.label ?? "";

  const groups = useMemo(
    () => Array.from(new Set((rows ?? []).map((r) => r.event_group).filter(Boolean))) as string[],
    [rows],
  );
  const shown = (rows ?? []).filter(
    (r) =>
      (!q || r.name.toLowerCase().includes(q.toLowerCase())) &&
      (!sex || r.sex === sex) &&
      (!group || r.event_group === group),
  );

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const a = await api<Athlete>("/athletes", {
        method: "POST",
        json: { ...form, grad_year: form.grad_year ? Number(form.grad_year) : null, event_group: form.event_group || null },
      });
      router.push(`/athletes/${a.id}`);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <div className="stack">
      <div className="row between">
        <div>
          <h1>Roster</h1>
          <div className="muted small">{rows ? `${rows.length} athletes${seasonLabel ? ` · ${seasonLabel}` : ""}` : "Loading…"}</div>
        </div>
        <div className="row">
          <Link href="/import"><button className="secondary">Import spreadsheet</button></Link>
          <Link href="/import/athletic"><button className="secondary">Import from Athletic.net</button></Link>
          <button onClick={() => setAdding(!adding)}>Add athlete</button>
        </div>
      </div>

      {seasons && (
        <div className="panel" style={{ padding: "12px 16px" }}>
          <SeasonBar data={seasons} onChange={setSeasons} />
          <div className="muted small" style={{ marginTop: 6 }}>
            The current season is what athlete pages, season bests and formulas use. Automatic follows the calendar; pick one to
            stay on it (for example while your team is still racing cross country).
          </div>
        </div>
      )}

      {adding && (
        <form className="panel form" onSubmit={add}>
          <label>First name<input value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} required /></label>
          <label>Last name<input value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} /></label>
          <label>Boys / Girls
            <select value={form.sex} onChange={(e) => setForm({ ...form, sex: e.target.value })}>
              <option value="M">Boys</option><option value="F">Girls</option>
            </select>
          </label>
          <label>Grad year<input inputMode="numeric" value={form.grad_year} onChange={(e) => setForm({ ...form, grad_year: e.target.value })} /></label>
          <label>Event group<input value={form.event_group} onChange={(e) => setForm({ ...form, event_group: e.target.value })} placeholder="Sprints, 400, Distance…" /></label>
          <button>Save</button>
        </form>
      )}
      {error && <div className="err">{error}</div>}

      <div className="panel">
        <div className="row" style={{ marginBottom: 12 }}>
          <input placeholder="Search name" value={q} onChange={(e) => setQ(e.target.value)} />
          <select value={sex} onChange={(e) => setSex(e.target.value)}>
            <option value="">Boys and girls</option><option value="M">Boys</option><option value="F">Girls</option>
          </select>
          <select value={group} onChange={(e) => setGroup(e.target.value)}>
            <option value="">All event groups</option>
            {groups.map((g) => <option key={g}>{g}</option>)}
          </select>
          <label className="check"><input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} />Show inactive</label>
        </div>
        {rows && rows.length === 0 ? (
          <p className="muted">No athletes yet. Add one, or import your roster from a spreadsheet.</p>
        ) : (
          <>
          <ul className="cards show-mobile">
            {shown.map((r) => (
              <li key={r.id}>
                <Link href={`/athletes/${r.id}`} className="card">
                  <div className="row between" style={{ flexWrap: "nowrap" }}>
                    <b>{r.name}</b>
                    {r.summary?.limiter && <span className="badge">{r.summary.limiter}</span>}
                  </div>
                  <div className="muted small">
                    {[sexLabel(r.sex), r.grad_year, r.event_group, !r.active && "inactive"].filter(Boolean).join(" · ")}
                  </div>
                  <div className="small" style={{ marginTop: 4, color: "var(--text)" }}>
                    {keyPredictions(r.summary).map((p) => (
                      <span key={p.event} style={{ marginRight: 12, whiteSpace: "nowrap" }}>{eventName(p.event)} <b>{fmtTime(p.value)}</b></span>
                    ))}
                    {!r.summary && <span className="muted">No marks yet</span>}
                  </div>
                  {topBests(r.season_bests).length > 0 && (
                    <div className="small muted" style={{ marginTop: 2 }}>
                      SB {topBests(r.season_bests).map((b) => `${b.label} ${fmtTime(b.value)}`).join(" · ")}
                    </div>
                  )}
                </Link>
              </li>
            ))}
          </ul>
          <table className="hide-mobile">
            <thead>
              <tr>
                <th>Name</th><th></th><th>Grad</th><th>Group</th>
                <th>Biggest Improvement Opportunity</th><th>Predictions (most likely)</th>
                <th title={seasonLabel}>Season Bests</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id} className="clickable" onClick={() => router.push(`/athletes/${r.id}`)}>
                  <td><Link href={`/athletes/${r.id}`}>{r.name}</Link>{!r.active && <span className="badge grey" style={{ marginLeft: 6 }}>inactive</span>}</td>
                  <td className="muted">{sexLabel(r.sex)}</td>
                  <td>{r.grad_year ?? ""}</td>
                  <td>{r.event_group ?? ""}</td>
                  <td>{r.summary?.limiter ? <span className="badge">{r.summary.limiter}</span> : <span className="muted small">—</span>}</td>
                  <td className="small">
                    {keyPredictions(r.summary).map((p) => (
                      <span key={p.event} style={{ marginRight: 12 }}>{eventName(p.event)} <b>{fmtTime(p.value)}</b></span>
                    ))}
                    {!r.summary && <span className="muted">No marks yet</span>}
                  </td>
                  <td className="small">
                    {topBests(r.season_bests).map((b) => (
                      <span key={b.key} style={{ marginRight: 12, whiteSpace: "nowrap" }}>{b.label} <b>{fmtTime(b.value)}</b></span>
                    ))}
                    {topBests(r.season_bests).length === 0 && <span className="muted">—</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </>
        )}
      </div>
    </div>
  );
}

export default function Page() {
  return <Shell><Roster /></Shell>;
}
