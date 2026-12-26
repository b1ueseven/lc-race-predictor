"use client";

import { useState } from "react";
import { PrBadge, prGain } from "@/components/Pr";
import { api, Mark, Meta, Predictions } from "@/lib/api";
import { countsToward } from "@/lib/practice";
import { eventName, fmtTime, parseTime, today, venueForDate, WIND_EVENTS, windClass } from "@/lib/format";

type Done = (p: Predictions) => void;

export function RaceForm({ athleteId, meta, onSaved }: { athleteId: number; meta: Meta; onSaved: Done }) {
  const [f, setF] = useState(() => {
    const date = today(), venue: string = venueForDate(date);
    return { date, event: venue === "xc" ? "5000m" : "400m", time: "", kind: "race", venue, hand_timed: false, wind: "", meet: "" };
  });
  const [venuePicked, setVenuePicked] = useState(false); // once the coach chooses Where, the date stops changing it
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [newPr, setNewPr] = useState<Mark | null>(null); // the race just saved, when it is the athlete's PR
  const isXc = f.venue === "xc";
  const isRelay = f.kind === "relay_split";
  const eventChoices = isXc
    ? meta.events.filter((e) => meta.xc_events.includes(e.code))
    : isRelay
      ? meta.events.filter((e) => meta.relay_legs.includes(e.code))
      : meta.events;
  const showWind = !isXc && WIND_EVENTS.includes(f.event);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const mark = parseTime(f.time);
    if (mark === null) { setError("Enter a time like 52.31 or 2:05.4."); return; }
    setBusy(true); setError(""); setNewPr(null);
    try {
      const r = await api<{ mark: Mark; predictions: Predictions }>(`/athletes/${athleteId}/marks`, {
        method: "POST",
        json: { date: f.date, event: f.event, mark, kind: f.kind, venue: f.venue, hand_timed: f.hand_timed,
          wind: showWind && f.wind !== "" ? Number(f.wind) : null, meet: f.meet || null },
      });
      onSaved(r.predictions);
      setF({ ...f, time: "", wind: "" });
      if (r.mark.pr?.current) setNewPr(r.mark);
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  function withVenue(venue: string) {
    if (venue === f.venue) return f;
    // Cross country starts on the 5K; back on the track, don't leave the 5K selected.
    const event = venue === "xc" ? "5000m" : f.venue === "xc" ? "400m" : f.event;
    return { ...f, venue, event, kind: venue === "xc" ? "race" : f.kind };
  }
  function setVenue(venue: string) { setVenuePicked(true); setF(withVenue(venue)); }
  function setDate(date: string) { setF({ ...(date && !venuePicked ? withVenue(venueForDate(date)) : f), date }); }

  return (
    <form onSubmit={submit}>
      <div className="form">
        <label>Date<input type="date" value={f.date} onChange={(e) => setDate(e.target.value)} required /></label>
        <label>Where
          <select value={f.venue} onChange={(e) => setVenue(e.target.value)}>
            <option value="outdoor">Outdoor Track</option><option value="indoor">Indoor Track</option><option value="xc">Cross Country</option>
          </select>
        </label>
        {!isXc && (
          <label>Type
            <select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value, event: e.target.value === "relay_split" ? "400m" : f.event })}>
              <option value="race">Race</option><option value="relay_split">Relay Split</option>
            </select>
          </label>
        )}
        <label>{isRelay ? "Leg" : "Event"}
          <select value={f.event} onChange={(e) => setF({ ...f, event: e.target.value })}>
            {eventChoices.map((e) => <option key={e.code} value={e.code}>{e.name.replace("Steeplechase", "Steeple")}</option>)}
          </select>
        </label>
        <label>Time<input value={f.time} onChange={(e) => setF({ ...f, time: e.target.value })} placeholder="52.31 or 2:05.4" required /></label>
        {showWind && <label>Wind (m/s)<input inputMode="decimal" value={f.wind} onChange={(e) => setF({ ...f, wind: e.target.value })} placeholder="+1.2" /></label>}
        <label className="wide">Meet<input value={f.meet} onChange={(e) => setF({ ...f, meet: e.target.value })} /></label>
        {!isXc && <label className="check"><input type="checkbox" checked={f.hand_timed} onChange={(e) => setF({ ...f, hand_timed: e.target.checked })} />Hand Timed</label>}
        <button disabled={busy}>Save Race</button>
      </div>
      <div role="status">
        {newPr?.pr && (
          <div className="pr-saved"><PrBadge /> <span>New {eventName(newPr.pr.event)} PR: <b className={windClass(newPr.wind)}>{fmtTime(newPr.mark)}</b>, {prGain(newPr.pr.improvement)} faster than before</span></div>
        )}
      </div>
      {error && <div className="err" style={{ marginTop: 8 }}>{error}</div>}
    </form>
  );
}

/** Whether the workout being typed can move a prediction, before a coach puts time into it. */
export function CountsNote({ text }: { text: string }) {
  return <p className="small counts-note" role="status">{text}</p>;
}

export function WorkoutForm({ athleteId, meta, onSaved }: { athleteId: number; meta: Meta; onSaved: Done }) {
  const blank = { date: today(), workout_type: meta.workout_types[0], description: "", distance_m: "", rep_times: "",
    rest_min: "", timing: "Hand", fatigue: "", effort: "", notes: "" };
  const [f, setF] = useState(blank);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const reps = f.rep_times.split(/[,;\s]+/).filter(Boolean).map(parseTime);
    if (reps.some((r) => r === null)) { setError("Rep times: separate with commas, e.g. 38.2, 38.9, 39.5"); return; }
    setBusy(true); setError("");
    try {
      const r = await api<{ predictions: Predictions }>(`/athletes/${athleteId}/workouts`, {
        method: "POST",
        json: { date: f.date, workout_type: f.workout_type, description: f.description || null,
          distance_m: f.distance_m ? Number(f.distance_m) : null, rep_times: reps,
          rest_min: f.rest_min ? Number(f.rest_min) : null, timing: f.timing || null,
          fatigue: f.fatigue ? Number(f.fatigue) : null,
          effort: f.effort ? Number(f.effort) : null, notes: f.notes || null },
      });
      onSaved(r.predictions);
      setF({ ...blank, date: f.date, workout_type: f.workout_type });
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  const distance = Number(f.distance_m);
  return (
    <form onSubmit={submit}>
      <div className="form">
        <label>Date<input type="date" value={f.date} onChange={set("date")} required /></label>
        <label className="wide">Workout Type
          <select value={f.workout_type} onChange={set("workout_type")}>
            {meta.workout_types.map((t) => <option key={t}>{t}</option>)}
          </select>
        </label>
        <label>Rep Distance (m)<input inputMode="numeric" value={f.distance_m} onChange={set("distance_m")} /></label>
        <label className="wide">Rep Times<input value={f.rep_times} onChange={set("rep_times")} placeholder="38.2, 38.9, 39.5" /></label>
        <label>Rest (min)<input inputMode="decimal" value={f.rest_min} onChange={set("rest_min")} /></label>
        <label>Timing
          <select value={f.timing} onChange={set("timing")}><option>Hand</option><option>FAT</option><option>GPS Watch</option></select>
        </label>
        <label>Effort (100% = All-Out)
          <select value={f.effort} onChange={set("effort")}><option value="">—</option>{[100, 95, 90, 85, 80, 75, 70].map((n) => <option key={n} value={n}>{n}%</option>)}</select>
        </label>
        <label>Fatigue (1 Fresh – 5 Exhausted)
          <select value={f.fatigue} onChange={set("fatigue")}><option value="">—</option>{[1, 2, 3, 4, 5].map((n) => <option key={n}>{n}</option>)}</select>
        </label>
        <label className="wide">Description / Notes<input value={f.description} onChange={set("description")} placeholder="e.g. 3x300 at goal pace" /></label>
        <button disabled={busy}>Save Workout</button>
      </div>
      {distance > 0 && <CountsNote text={countsToward(meta.workout_rules, { type: f.workout_type, distances: [distance], flying: false,
        effort: f.effort ? Number(f.effort) : null, date: f.date }, today())} />}
      <p className="muted small" style={{ marginBottom: 0 }}>
        Optional. Flying 30s and 120, 150, 200 and 300 reps nudge sprint predictions. Effort is the rep&apos;s speed against the athlete&apos;s best possible at that distance, so the same time at 90% counts for more than at 100%. Controlled reps never slow a prediction; all-out reps and time trials can. These are early estimates until this season&apos;s results can test them.
      </p>
      {error && <div className="err">{error}</div>}
    </form>
  );
}
