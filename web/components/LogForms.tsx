"use client";

import { useState } from "react";
import { api, Meta, Predictions } from "@/lib/api";
import { parseTime, today } from "@/lib/format";

type Done = (p: Predictions) => void;

export function RaceForm({ athleteId, meta, onSaved }: { athleteId: number; meta: Meta; onSaved: Done }) {
  const blank = { date: today(), event: "400m", time: "", kind: "race", venue: "outdoor", hand_timed: false, wind: "", meet: "" };
  const [f, setF] = useState(blank);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const isXc = f.venue === "xc";
  const isRelay = f.kind === "relay_split";
  const eventChoices = isXc
    ? meta.events.filter((e) => meta.xc_events.includes(e.code))
    : isRelay
      ? meta.events.filter((e) => meta.relay_legs.includes(e.code))
      : meta.events;
  const showWind = !isXc && ["55m", "60m", "100m", "200m", "100mH", "110mH"].includes(f.event);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const mark = parseTime(f.time);
    if (mark === null) { setError("Enter a time like 52.31 or 2:05.4."); return; }
    setBusy(true); setError("");
    try {
      const r = await api<{ predictions: Predictions }>(`/athletes/${athleteId}/marks`, {
        method: "POST",
        json: { date: f.date, event: f.event, mark, kind: f.kind, venue: f.venue, hand_timed: f.hand_timed,
          wind: showWind && f.wind !== "" ? Number(f.wind) : null, meet: f.meet || null },
      });
      onSaved(r.predictions);
      setF({ ...f, time: "", wind: "" });
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  function setVenue(venue: string) {
    const event = venue === "xc" ? "5000m" : f.event;
    setF({ ...f, venue, event, kind: venue === "xc" ? "race" : f.kind });
  }

  return (
    <form onSubmit={submit}>
      <div className="form">
        <label>Date<input type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} required /></label>
        <label>Where
          <select value={f.venue} onChange={(e) => setVenue(e.target.value)}>
            <option value="outdoor">Outdoor track</option><option value="indoor">Indoor track</option><option value="xc">Cross country</option>
          </select>
        </label>
        {!isXc && (
          <label>Type
            <select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value, event: e.target.value === "relay_split" ? "400m" : f.event })}>
              <option value="race">Race</option><option value="relay_split">Relay split</option>
            </select>
          </label>
        )}
        <label>{isRelay ? "Leg" : "Event"}
          <select value={f.event} onChange={(e) => setF({ ...f, event: e.target.value })}>
            {eventChoices.map((e) => <option key={e.code} value={e.code}>{e.name}</option>)}
          </select>
        </label>
        <label>Time<input value={f.time} onChange={(e) => setF({ ...f, time: e.target.value })} placeholder="52.31 or 2:05.4" required /></label>
        {showWind && <label>Wind (m/s)<input inputMode="decimal" value={f.wind} onChange={(e) => setF({ ...f, wind: e.target.value })} placeholder="+1.2" /></label>}
        <label className="wide">Meet<input value={f.meet} onChange={(e) => setF({ ...f, meet: e.target.value })} /></label>
        {!isXc && <label className="check"><input type="checkbox" checked={f.hand_timed} onChange={(e) => setF({ ...f, hand_timed: e.target.checked })} />Hand timed</label>}
        <button disabled={busy}>Save race</button>
      </div>
      {error && <div className="err" style={{ marginTop: 8 }}>{error}</div>}
    </form>
  );
}

export function WorkoutForm({ athleteId, meta, onSaved }: { athleteId: number; meta: Meta; onSaved: Done }) {
  const blank = { date: today(), workout_type: meta.workout_types[0], description: "", distance_m: "", rep_times: "",
    rest_min: "", timing: "Hand", fatigue: "", notes: "" };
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
          fatigue: f.fatigue ? Number(f.fatigue) : null, notes: f.notes || null },
      });
      onSaved(r.predictions);
      setF({ ...blank, date: f.date, workout_type: f.workout_type });
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  return (
    <form onSubmit={submit}>
      <div className="form">
        <label>Date<input type="date" value={f.date} onChange={set("date")} required /></label>
        <label className="wide">Workout type
          <select value={f.workout_type} onChange={set("workout_type")}>
            {meta.workout_types.map((t) => <option key={t}>{t}</option>)}
          </select>
        </label>
        <label>Rep distance (m)<input inputMode="numeric" value={f.distance_m} onChange={set("distance_m")} /></label>
        <label className="wide">Rep times<input value={f.rep_times} onChange={set("rep_times")} placeholder="38.2, 38.9, 39.5" /></label>
        <label>Rest (min)<input inputMode="decimal" value={f.rest_min} onChange={set("rest_min")} /></label>
        <label>Timing
          <select value={f.timing} onChange={set("timing")}><option>Hand</option><option>FAT</option><option>GPS watch</option></select>
        </label>
        <label>Fatigue (1 fresh – 5 exhausted)
          <select value={f.fatigue} onChange={set("fatigue")}><option value="">—</option>{[1, 2, 3, 4, 5].map((n) => <option key={n}>{n}</option>)}</select>
        </label>
        <label className="wide">Description / notes<input value={f.description} onChange={set("description")} placeholder="e.g. 3x300 at goal pace" /></label>
        <button disabled={busy}>Save workout</button>
      </div>
      <p className="muted small" style={{ marginBottom: 0 }}>
        Optional. Flying 30s and 150/200/300 special endurance reps refine sprint predictions now; everything else is kept so it can be tested against race results later.
      </p>
      {error && <div className="err">{error}</div>}
    </form>
  );
}
