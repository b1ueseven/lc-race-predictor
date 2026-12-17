"use client";

import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { OpportunityPanel, PredictionsPanel } from "@/components/Insights";
import { RaceForm, WorkoutForm } from "@/components/LogForms";
import { api, Athlete, History, Meta, Predictions, Season } from "@/lib/api";
import { eventName, fmtTime, sexLabel, shortDate } from "@/lib/format";

type ProfileResp = { athlete: Athlete; seasons: Season[]; current_season_id: number };

function AthletePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [info, setInfo] = useState<ProfileResp | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [preds, setPreds] = useState<Predictions | null>(null);
  const [type, setType] = useState("Current Fitness");
  const [seasonId, setSeasonId] = useState<number | null>(null);
  const [hist, setHist] = useState<History | null>(null);
  const [logTab, setLogTab] = useState<"race" | "workout">("race");
  const [histTab, setHistTab] = useState<"races" | "workouts" | "accuracy">("races");
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");

  const loadInfo = useCallback(() => api<ProfileResp>(`/athletes/${id}`).then((r) => {
    setInfo(r);
    setSeasonId((s) => s ?? r.current_season_id);
  }).catch((e) => setError(e.message)), [id]);
  const loadPreds = useCallback(() => api<Predictions>(`/athletes/${id}/predictions?prediction_type=${encodeURIComponent(type)}`)
    .then(setPreds).catch((e) => setError(e.message)), [id, type]);
  const loadHist = useCallback(() => {
    if (seasonId) api<History>(`/athletes/${id}/history?season_id=${seasonId}`).then(setHist).catch((e) => setError(e.message));
  }, [id, seasonId]);

  useEffect(() => { loadInfo(); api<Meta>("/meta").then(setMeta); }, [loadInfo]);
  useEffect(() => { loadPreds(); }, [loadPreds]);
  useEffect(() => { loadHist(); }, [loadHist]);

  function afterChange(p: Predictions) {
    if (type === "Current Fitness") setPreds(p); else loadPreds();
    loadInfo();
    loadHist();
  }

  async function del(path: string) {
    if (!window.confirm("Delete this entry? Predictions will update.")) return;
    const r = await api<{ predictions: Predictions }>(path, { method: "DELETE" });
    afterChange(r.predictions);
  }

  if (error) return <div className="err">{error}</div>;
  if (!info || !meta) return <div className="muted">Loading…</div>;
  const a = info.athlete;
  const isCurrent = seasonId === info.current_season_id;

  return (
    <div className="stack">
      <div className="row between">
        <div>
          <h1>{a.name}{!a.active && <span className="badge grey" style={{ marginLeft: 8 }}>inactive</span>}</h1>
          <div className="muted small">
            {sexLabel(a.sex)}{a.grad_year ? ` · Class of ${a.grad_year}` : ""}{a.event_group ? ` · ${a.event_group}` : ""}{a.code ? ` · ID ${a.code}` : ""}
          </div>
        </div>
        <div className="row">
          <label>Season
            <select value={seasonId ?? ""} onChange={(e) => setSeasonId(Number(e.target.value))}>
              {info.seasons.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          <button className="secondary" onClick={() => setEditing(!editing)}>Edit athlete</button>
        </div>
      </div>

      {editing && <EditAthlete athlete={a} onDone={(deleted) => { if (deleted) router.push("/roster"); else { setEditing(false); loadInfo(); loadPreds(); } }} />}

      <div className="grid2">
        <div className="stack">
          {preds && <PredictionsPanel data={preds} seasonBests={hist?.season_bests ?? {}} type={type} setType={setType} types={meta.prediction_types} />}
          {preds && <div className="show-mobile"><OpportunityPanel profile={preds.profile} /></div>}
          <div className="panel">
            <div className="tabs">
              <button className={logTab === "race" ? "active" : ""} onClick={() => setLogTab("race")}>Log a race</button>
              <button className={logTab === "workout" ? "active" : ""} onClick={() => setLogTab("workout")}>Log a workout (optional)</button>
            </div>
            {logTab === "race"
              ? <RaceForm athleteId={a.id} meta={meta} onSaved={afterChange} />
              : <WorkoutForm athleteId={a.id} meta={meta} onSaved={afterChange} />}
          </div>
        </div>
        <div className="stack hide-mobile">
          {preds && <OpportunityPanel profile={preds.profile} />}
        </div>
      </div>

      <div className="panel">
        <div className="row between">
          <h2 style={{ margin: 0 }}>{hist?.season.name ?? ""} season{isCurrent ? "" : " (past)"}</h2>
        </div>
        <div className="tabs" style={{ marginTop: 10 }}>
          <button className={histTab === "races" ? "active" : ""} onClick={() => setHistTab("races")}>Races ({hist?.marks.length ?? 0})</button>
          <button className={histTab === "workouts" ? "active" : ""} onClick={() => setHistTab("workouts")}>Workouts ({hist?.workouts.length ?? 0})</button>
          <button className={histTab === "accuracy" ? "active" : ""} onClick={() => setHistTab("accuracy")}><span className="hide-mobile">Prediction vs result</span><span className="show-mobile-inline">Accuracy</span></button>
        </div>
        {hist && histTab === "races" && (
          hist.marks.length === 0 ? <p className="muted">No races this season.</p> : (
            <div className="table-scroll"><table>
              <thead><tr><th>Date</th><th>Event</th><th className="num">Time</th><th>Meet</th><th className="hide-mobile"></th><th></th></tr></thead>
              <tbody>
                {hist.marks.map((m) => (
                  <tr key={m.id}>
                    <td className="nowrap"><span className="hide-mobile">{m.date}</span><span className="show-mobile-inline">{shortDate(m.date)}</span></td>
                    <td>{m.venue === "xc" ? `${eventName(m.event)} XC` : eventName(m.event)}{m.kind === "relay_split" && " split"}{m.venue === "indoor" && " (indoor)"}</td>
                    <td className="num nowrap">{fmtTime(m.mark)}{m.hand_timed && " h"}{m.wind !== null && <span className="muted small"> ({m.wind > 0 ? "+" : ""}{m.wind})</span>}</td>
                    <td className="small">{m.meet}</td>
                    <td className="small muted hide-mobile">{m.source === "manual" ? "" : m.source}</td>
                    <td><button className="link small" onClick={() => del(`/marks/${m.id}`)} aria-label="Delete race"><span className="hide-mobile">Delete</span><span className="show-mobile-inline">✕</span></button></td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )
        )}
        {hist && histTab === "workouts" && (
          hist.workouts.length === 0 ? <p className="muted">No workouts logged this season. Logging workouts is optional.</p> : (
            <div className="table-scroll"><table>
              <thead><tr><th>Date</th><th>Type</th><th>Reps</th><th className="num">Rest</th><th className="num">Fatigue</th><th>Notes</th><th></th></tr></thead>
              <tbody>
                {hist.workouts.map((w) => (
                  <tr key={w.id}>
                    <td className="nowrap">{shortDate(w.date)}</td>
                    <td>{w.workout_type}{w.distance_m ? ` · ${w.distance_m}m` : ""}</td>
                    <td className="small">{w.rep_times.map((t) => fmtTime(t)).join(", ")}</td>
                    <td className="num">{w.rest_min ?? ""}</td>
                    <td className="num">{w.fatigue ?? ""}</td>
                    <td className="small">{[w.description, w.notes].filter(Boolean).join(" · ")}</td>
                    <td><button className="link small" onClick={() => del(`/workouts/${w.id}`)} aria-label="Delete workout"><span className="hide-mobile">Delete</span><span className="show-mobile-inline">✕</span></button></td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )
        )}
        {hist && histTab === "accuracy" && (
          hist.timeline.length === 0 ? <p className="muted">After two races in a predicted event, this shows what the app predicted before each race and how the athlete did.</p> : (
            <>
              <div className="table-scroll"><table>
                <thead><tr><th>Date</th><th>Event</th><th className="num">Predicted before</th><th className="num">Range</th><th className="num">Result</th><th className="num">Difference</th><th></th></tr></thead>
                <tbody>
                  {hist.timeline.map((t, i) => (
                    <tr key={i}>
                      <td className="nowrap">{shortDate(t.date)}</td><td>{eventName(t.event)}</td>
                      <td className="num">{fmtTime(t.predicted)}</td>
                      <td className="num small">{fmtTime(t.range_low)} – {fmtTime(t.range_high)}</td>
                      <td className="num"><b>{fmtTime(t.actual)}</b></td>
                      <td className="num" style={{ color: t.error < 0 ? "var(--good)" : undefined }}>{t.error > 0 ? "+" : ""}{t.error.toFixed(2)}</td>
                      <td className="small">{t.in_range ? <span className="ok">in range</span> : <span className="muted">outside</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table></div>
              <p className="muted small">Negative difference: faster than predicted. Uses today&apos;s models replayed on the marks logged before each race.</p>
            </>
          )
        )}
      </div>
    </div>
  );
}

function EditAthlete({ athlete, onDone }: { athlete: Athlete; onDone: (deleted: boolean) => void }) {
  const [f, setF] = useState({ first_name: athlete.first_name, last_name: athlete.last_name, sex: athlete.sex,
    grad_year: athlete.grad_year?.toString() ?? "", event_group: athlete.event_group ?? "", code: athlete.code ?? "", active: athlete.active });
  const [error, setError] = useState("");

  async function save(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api(`/athletes/${athlete.id}`, { method: "PATCH", json: { ...f, grad_year: f.grad_year ? Number(f.grad_year) : null,
        event_group: f.event_group || null, code: f.code || null } });
      onDone(false);
    } catch (err) { setError((err as Error).message); }
  }
  async function remove() {
    if (!window.confirm(`Permanently delete ${athlete.name} and every race and workout logged for them? This can't be undone.`)) return;
    await api(`/athletes/${athlete.id}`, { method: "DELETE" });
    onDone(true);
  }
  async function exportData() {
    const data = await api(`/athletes/${athlete.id}/export`);
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url; link.download = `${athlete.name.replace(/\s+/g, "-")}-data.json`; link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <form className="panel" onSubmit={save}>
      <div className="form">
        <label>First name<input value={f.first_name} onChange={(e) => setF({ ...f, first_name: e.target.value })} required /></label>
        <label>Last name<input value={f.last_name} onChange={(e) => setF({ ...f, last_name: e.target.value })} /></label>
        <label>Boys / Girls<select value={f.sex} onChange={(e) => setF({ ...f, sex: e.target.value as "M" | "F" })}><option value="M">Boys</option><option value="F">Girls</option></select></label>
        <label>Grad year<input value={f.grad_year} onChange={(e) => setF({ ...f, grad_year: e.target.value })} /></label>
        <label>Event group<input value={f.event_group} onChange={(e) => setF({ ...f, event_group: e.target.value })} /></label>
        <label>Athlete ID<input value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} /></label>
        <label className="check"><input type="checkbox" checked={f.active} onChange={(e) => setF({ ...f, active: e.target.checked })} />Active</label>
        <button>Save</button>
      </div>
      {error && <div className="err">{error}</div>}
      <div className="row" style={{ marginTop: 14 }}>
        <button type="button" className="secondary" onClick={exportData}>Download all data</button>
        <button type="button" className="danger" onClick={remove}>Delete athlete</button>
      </div>
    </form>
  );
}

export default function Page() {
  return <Shell><AthletePage /></Shell>;
}
