"use client";

import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { GroupFields, groupLabel } from "@/components/EventGroups";
import { PageTop } from "@/components/PageTop";
import Shell from "@/components/Shell";
import { OpportunityPanel, PredictionsPanel } from "@/components/Insights";
import { RaceForm, WorkoutForm } from "@/components/LogForms";
import { ImportRaces } from "@/components/ImportRaces";
import { AccuracyTab, CoachPanel } from "@/components/CoachPanel";
import { NewPrs, PrBadge } from "@/components/Pr";
import { Est } from "@/components/EstDate";
import { ProgressPanel } from "@/components/ProgressChart";
import { api, Athlete, CoachView, History, Mark, Meta, StandingPr, Predictions, Season } from "@/lib/api";
import { eventName, fmtTime, sexLabel, shortDate, usDate, windClass } from "@/lib/format";

type ProfileResp = { athlete: Athlete; seasons: Season[]; current_season_id: number; new_prs: StandingPr[] };
type SeasonRaces = Season & { marks: Mark[]; season_bests: Record<string, number> };
const TABS = [["predictions", "Predictions"], ["progress", "Progress"], ["history", "History"]] as const;
type Tab = (typeof TABS)[number][0];
type RaceYear = { year: number; races: number };
type RacesResp = { year: number | null; years: RaceYear[]; seasons: SeasonRaces[] };

/** Meet name if there is one; otherwise where the race came from (imports have no meet name). */
function meetText(m: Mark) {
  if (m.meet) return m.meet;
  if (m.source?.startsWith("athletic")) return <span className="muted">Athletic.net import</span>;
  if (m.source && m.source !== "manual") return <span className="muted">Imported</span>;
  return "";
}

function AthletePage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [info, setInfo] = useState<ProfileResp | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [preds, setPreds] = useState<Predictions | null>(null);
  const [type, setType] = useState("Current Fitness");
  const [fatigue, setFatigue] = useState(3);
  const [seasonId, setSeasonId] = useState<number | null>(null);
  const [hist, setHist] = useState<History | null>(null);
  const [tab, setTab] = useState<Tab>("predictions");
  const [progressEvent, setProgressEvent] = useState<string | null>(null); // null: the event raced most
  const [logging, setLogging] = useState(false); // the Log or Import box, opened from the top of the page
  // History loads races one calendar year at a time, newest first, and only once its tab is opened.
  const [raceYears, setRaceYears] = useState<RaceYear[] | null>(null);
  const [yearRaces, setYearRaces] = useState<Record<number, SeasonRaces[]>>({});
  const [loadingYear, setLoadingYear] = useState<number | null>(null);
  const [coachView, setCoachView] = useState<CoachView | null>(null);
  const [logTab, setLogTab] = useState<"race" | "workout" | "import">("race");
  const [histTab, setHistTab] = useState<"races" | "workouts" | "accuracy">("races");
  const [editing, setEditing] = useState(false);
  const [changes, setChanges] = useState(0); // bumps after every change so the progress chart reloads
  const [error, setError] = useState("");

  const loadInfo = useCallback(() => api<ProfileResp>(`/athletes/${id}`).then((r) => {
    setInfo(r);
    setSeasonId((s) => s ?? r.current_season_id);
  }).catch((e) => setError(e.message)), [id]);
  const loadPreds = useCallback(() => api<Predictions>(`/athletes/${id}/predictions?prediction_type=${encodeURIComponent(type)}&fatigue=${fatigue}`)
    .then(setPreds).catch((e) => setError(e.message)), [id, type, fatigue]);
  const loadHist = useCallback(() => {
    if (seasonId) api<History>(`/athletes/${id}/history?season_id=${seasonId}`).then(setHist).catch((e) => setError(e.message));
  }, [id, seasonId]);

  const loadYear = useCallback((year: number | "latest") => {
    if (year !== "latest") setLoadingYear(year);
    return api<RacesResp>(`/athletes/${id}/races?${year === "latest" ? "latest=true" : `year=${year}`}`)
      .then((r) => {
        setRaceYears(r.years);
        if (r.year !== null) setYearRaces((prev) => ({ ...prev, [r.year as number]: r.seasons }));
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoadingYear(null));
  }, [id]);

  // After a change, reload the years already showing (or the newest one if none are yet).
  const loadedYears = Object.keys(yearRaces).map(Number)
    .filter((y) => !raceYears || raceYears.some((r) => r.year === y)).sort((x, y) => y - x);
  const loadRaces = useCallback(() => {
    if (tab !== "history") { setRaceYears(null); setYearRaces({}); return; }
    Object.keys(yearRaces).map(Number).forEach((y) => loadYear(y));
    loadYear("latest"); // picks up a race logged in a newer year
  }, [tab, yearRaces, loadYear]);

  // The tab, and the event on Progress, are kept in the address, so Back and Reload return to them and a list about
  // one event (Newly Declining on Home) can open right on it.
  useEffect(() => {
    const asked = new URLSearchParams(window.location.search);
    const known = TABS.find(([key]) => key === asked.get("tab"));
    if (known) setTab(known[0]);
    setProgressEvent(asked.get("event"));
  }, []);
  function pickTab(next: Tab, event = progressEvent) {
    setTab(next);
    setProgressEvent(event);
    window.history.replaceState(null, "", next === "predictions" ? window.location.pathname
      : `?tab=${next}${next === "progress" && event ? `&event=${encodeURIComponent(event)}` : ""}`);
  }
  const needRaces = tab === "history" && raceYears === null;
  useEffect(() => { if (needRaces) loadYear("latest"); }, [needRaces, loadYear]);

  const loadCoach = useCallback(() => api<CoachView>(`/athletes/${id}/coach`).then(setCoachView)
    .catch((e) => setError(e.message)), [id]);

  useEffect(() => { loadInfo(); loadCoach(); api<Meta>("/meta").then(setMeta).catch((e) => setError(e.message)); }, [loadInfo, loadCoach]);
  useEffect(() => { loadPreds(); }, [loadPreds]);
  useEffect(() => { loadHist(); }, [loadHist]);

  function afterChange(p: Predictions) {
    if (type === "Current Fitness" && fatigue === 3) setPreds(p); else loadPreds();
    loadInfo();
    loadHist();
    loadRaces();
    loadCoach();
    setChanges((n) => n + 1);
  }

  function saved(p: Predictions) {
    setLogging(true); // stays open for the next one, also after a new athlete's first race
    afterChange(p);
  }

  async function del(path: string) {
    if (!window.confirm("Delete this entry? Predictions will update.")) return;
    const r = await api<{ predictions: Predictions }>(path, { method: "DELETE" });
    afterChange(r.predictions);
  }

  if (error) return <LoadError error={error} />;
  if (!info || !meta) return <div className="muted">Loading…</div>;
  const a = info.athlete;
  const isCurrent = seasonId === info.current_season_id;
  const totalRaces = raceYears ? raceYears.reduce((n, y) => n + y.races, 0) : info.seasons.reduce((n, s) => n + (s.races ?? 0), 0);
  const isNew = totalRaces === 0; // nothing to predict from yet: lead with logging or importing a race
  const shownHist = isNew ? "workouts" : histTab;
  // Your Prediction goes under the shorter column, so neither ends in a long gap.
  const longList = (preds?.predictions.length ?? 0) > 3;
  const yours = coachView && <CoachPanel athleteId={a.id} view={coachView} meta={meta} onChange={() => { loadCoach(); loadHist(); }} />;
  const nextYear = raceYears?.find((y) => !(y.year in yearRaces) && (loadedYears.length === 0 || y.year < loadedYears[loadedYears.length - 1]));

  return (
    <div className="stack">
      <PageTop className="athlete-actions" title={<>{a.name}{!a.active && <span className="badge">Inactive</span>}</>}
        sub={<>{sexLabel(a.sex)}{a.grad_year ? ` · Class of ${a.grad_year}` : ""}{groupLabel(a) ? ` · ${groupLabel(a)}` : ""}{a.code ? ` · ID ${a.code}` : ""}</>}>
          {!isNew && <button aria-expanded={logging} onClick={() => { setLogTab("race"); setLogging(!logging); }}>Log a Race</button>}
          {!isNew && <label className="season-pick">Season
            <select value={seasonId ?? ""} onChange={(e) => setSeasonId(Number(e.target.value))}>
              {info.seasons.map((s) => <option key={s.id} value={s.id}>{s.label}{s.races ? ` (${s.races})` : ""}</option>)}
            </select>
          </label>}
          {!isNew && <button className="secondary" onClick={() => router.push(`/athletes/${a.id}/report`)}>Share<span className="hide-mobile"> Report</span></button>}
          <button className="secondary" onClick={() => setEditing(!editing)}>Edit<span className="hide-mobile"> Athlete</span></button>
      </PageTop>

      {editing && <EditAthlete athlete={a} onDone={(deleted) => { if (deleted) router.push("/roster"); else { setEditing(false); loadInfo(); loadPreds(); } }} />}

      {(isNew || logging) && <div className="panel">
        {!isNew && (
          <div className="row between" style={{ marginBottom: 10 }}>
            <h2 style={{ margin: 0 }}>Log or Import</h2>
            <button type="button" className="secondary" onClick={() => setLogging(false)}>Close</button>
          </div>
        )}
        {isNew && (
          <>
            <h2 style={{ marginBottom: 2 }}>Add {a.first_name}&apos;s First Race</h2>
            <p className="muted small" style={{ margin: "0 0 14px" }}>Log one, or import past races. Predictions and progress show up as soon as there&apos;s a race.</p>
          </>
        )}
        <div className="tabs">
          <button className={logTab === "race" ? "active" : ""} onClick={() => setLogTab("race")}><span className="hide-mobile">Log a Race</span><span className="show-mobile-inline">Race</span></button>
          <button className={logTab === "import" ? "active" : ""} onClick={() => setLogTab("import")}><span className="hide-mobile">Import Races</span><span className="show-mobile-inline">Import</span></button>
          <button className={logTab === "workout" ? "active" : ""} onClick={() => setLogTab("workout")}><span className="hide-mobile">Log a Workout (Optional)</span><span className="show-mobile-inline">Workout</span></button>
        </div>
        {logTab === "race" && <RaceForm athleteId={a.id} meta={meta} onSaved={saved} />}
        {logTab === "import" && <ImportRaces athleteId={a.id} name={a.first_name} onSaved={saved} />}
        {logTab === "workout" && <WorkoutForm athleteId={a.id} meta={meta} onSaved={saved} />}
      </div>}

      {!isNew && (
        <div className="tabs page-tabs" role="tablist" aria-label="Athlete page">
          {TABS.map(([key, label]) => (
            <button key={key} type="button" role="tab" aria-selected={tab === key} className={tab === key ? "active" : ""} onClick={() => pickTab(key)}>{label}</button>
          ))}
        </div>
      )}

      {(isNew || tab === "predictions") && info.new_prs.length > 0 && <NewPrs prs={info.new_prs} />}

      {/* The app's times and the coach's own, beside Furthest Behind (phones: one column, in that order). */}
      {!isNew && tab === "predictions" && <div className="grid2">
        <div className="stack">
          {preds && <PredictionsPanel data={preds} seasonBests={hist?.season_bests ?? {}} type={type} setType={setType} types={meta.prediction_types}
            fatigue={fatigue} setFatigue={setFatigue} />}
          {!longList && yours}
        </div>
        <div className="stack">
          {preds && <OpportunityPanel profile={preds.profile}
            today={type === "Current Fitness" && fatigue === 3 ? Object.fromEntries(preds.predictions.map((p) => [p.event, p.prediction])) : undefined} />}
          {longList && yours}
        </div>
      </div>}

      {!isNew && tab === "progress" && <ProgressPanel athleteId={a.id} version={changes} picked={progressEvent} onPick={(e) => pickTab("progress", e)} />}

      {isNew && coachView && coachView.picks.length > 0 && yours}

      {(isNew ? (hist?.workouts.length ?? 0) > 0 : tab === "history") && <div className="panel">
        {isNew ? <h2>Workouts</h2> : (
        <div className="tabs">
          <button className={histTab === "races" ? "active" : ""} onClick={() => setHistTab("races")}>All Races ({totalRaces})</button>
          <button className={histTab === "workouts" ? "active" : ""} onClick={() => setHistTab("workouts")}>Workouts ({hist?.workouts.length ?? 0})</button>
          <button className={histTab === "accuracy" ? "active" : ""} onClick={() => setHistTab("accuracy")}><span className="hide-mobile">Prediction vs. Result</span><span className="show-mobile-inline">Accuracy</span></button>
        </div>
        )}
        {shownHist !== "races" && hist && (
          <p className="muted small" style={{ margin: "0 0 6px" }}>
            {hist.season.label}{isCurrent ? "" : " (not the current season)"}. Change it with the Season box at the top.
          </p>
        )}
        {shownHist === "races" && (raceYears === null ? <p className="muted">Loading…</p> : raceYears.length === 0 ? <p className="muted">No races yet.</p> : <>
          {loadedYears.map((year) => (
            <div key={year} className="year-races">
              <h3 className="part year-head">{year}<span className="muted small"> · {raceYears.find((y) => y.year === year)?.races ?? 0} {raceYears.find((y) => y.year === year)?.races === 1 ? "race" : "races"}</span></h3>
              {yearRaces[year].map((g) => (
            <section key={g.id} className="season-races">
              <h3>
                {g.label}
                <span className="muted small"> · {g.marks.length} {g.marks.length === 1 ? "race" : "races"}{g.start_date.slice(0, 4) !== g.end_date.slice(0, 4) ? ` in ${year}` : ""}{g.id === info.current_season_id ? " · Current Season" : ""}</span>
              </h3>
              <div className="table-scroll"><table className="races">
                <thead><tr><th>Date</th><th>Event</th><th className="num">Time</th><th>Meet</th><th></th></tr></thead>
                <tbody>
                  {g.marks.map((m) => {
                    const key = m.venue === "xc" ? `xc:${m.event}` : m.event;
                    const pb = m.kind === "race" && g.season_bests[key] === m.mark;
                    return (
                      <tr key={m.id}>
                        <td className="nowrap"><span className="hide-mobile">{usDate(m.date)}</span><span className="show-mobile-inline">{shortDate(m.date)}</span><Est when={m.date_estimated} /></td>
                        <td>{eventName(key)}{m.kind === "relay_split" && " Split"}{m.venue === "indoor" && <span className="hide-mobile"> (Indoor)</span>}</td>
                        <td className="num nowrap"><span className={windClass(m.wind)}>{fmtTime(m.mark)}{m.hand_timed && " h"}</span>{m.wind !== null && <span className="muted small"> ({m.wind > 0 ? "+" : ""}{m.wind})</span>}{m.pr && <PrBadge past={!m.pr.current} />}{pb && !m.pr?.current && <span className="badge sb">SB</span>}</td>
                        <td className="small">{meetText(m)}</td>
                        <td className="num"><button className="link small" onClick={() => del(`/marks/${m.id}`)} aria-label="Delete race"><span className="hide-mobile">Delete</span><span className="show-mobile-inline">✕</span></button></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table></div>
            </section>
              ))}
            </div>
          ))}
          {nextYear && (
            <button className="secondary more-years" disabled={loadingYear !== null} onClick={() => loadYear(nextYear.year)}>
              {loadingYear !== null ? "Loading…" : `Load ${nextYear.year} (${nextYear.races} ${nextYear.races === 1 ? "Race" : "Races"})`}
            </button>
          )}
        </>)}
        {hist && shownHist === "workouts" && (
          hist.workouts.length === 0 ? <p className="muted">No workouts logged this season. Logging workouts is optional.</p> : (
            <div className="table-scroll"><table>
              <thead><tr><th>Date</th><th>Type</th><th>Reps</th><th className="num">Rest</th><th className="num">Effort</th><th className="num">Fatigue</th><th>Notes</th><th></th></tr></thead>
              <tbody>
                {hist.workouts.map((w) => (
                  <tr key={w.id}>
                    <td className="nowrap">{shortDate(w.date)}</td>
                    <td>{w.workout_type}{w.distance_m ? ` · ${w.distance_m}m` : ""}</td>
                    <td className="small">{w.rep_times.map((t) => fmtTime(t)).join(", ")}</td>
                    <td className="num">{w.rest_min ?? ""}</td>
                    <td className="num">{w.effort ? `${w.effort}%` : ""}</td>
                    <td className="num">{w.fatigue ?? ""}</td>
                    <td className="small">{[w.description, w.notes].filter(Boolean).join(" · ")}</td>
                    <td><button className="link small" onClick={() => del(`/workouts/${w.id}`)} aria-label="Delete workout"><span className="hide-mobile">Delete</span><span className="show-mobile-inline">✕</span></button></td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )
        )}
        {hist && shownHist === "accuracy" && <AccuracyTab rows={hist.timeline} accuracy={hist.accuracy} />}
      </div>}
    </div>
  );
}

function EditAthlete({ athlete, onDone }: { athlete: Athlete; onDone: (deleted: boolean) => void }) {
  const [f, setF] = useState({ first_name: athlete.first_name, last_name: athlete.last_name, sex: athlete.sex,
    grad_year: athlete.grad_year?.toString() ?? "", event_group: (athlete.event_group_picked && athlete.event_group) || "",
    event_group_2: athlete.event_group_2 ?? "", code: athlete.code ?? "", active: athlete.active });
  const [error, setError] = useState("");

  async function save(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api(`/athletes/${athlete.id}`, { method: "PATCH", json: { ...f, grad_year: f.grad_year ? Number(f.grad_year) : null,
        event_group: f.event_group || null, event_group_2: f.event_group_2 || null, code: f.code || null } });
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
      <h2>Edit Athlete</h2>
      <div className="form">
        <label>First Name<input value={f.first_name} onChange={(e) => setF({ ...f, first_name: e.target.value })} required /></label>
        <label>Last Name<input value={f.last_name} onChange={(e) => setF({ ...f, last_name: e.target.value })} /></label>
        <label>Boys / Girls<select value={f.sex} onChange={(e) => setF({ ...f, sex: e.target.value as "M" | "F" })}><option value="M">Boys</option><option value="F">Girls</option></select></label>
        <label>Grad Year<input value={f.grad_year} onChange={(e) => setF({ ...f, grad_year: e.target.value })} /></label>
        <GroupFields group={f.event_group} second={f.event_group_2} auto={athlete.event_group_auto}
          onChange={(event_group, event_group_2) => setF({ ...f, event_group, event_group_2 })} />
        <label>Athlete ID<input value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} /></label>
        <label className="check"><input type="checkbox" checked={f.active} onChange={(e) => setF({ ...f, active: e.target.checked })} />Active</label>
        <button>Save</button>
      </div>
      {error && <div className="err">{error}</div>}
      <div className="row" style={{ marginTop: 14 }}>
        <button type="button" className="secondary" onClick={exportData}>Download All Data</button>
        <button type="button" className="danger" onClick={remove}>Delete Athlete</button>
      </div>
    </form>
  );
}

export default function Page() {
  return <Shell><AthletePage /></Shell>;
}
