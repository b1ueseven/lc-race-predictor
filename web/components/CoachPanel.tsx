"use client";

import { useState } from "react";
import { AccuracyRow, api, CoachView, Meta, Pick, Predictions, TimelineRow } from "@/lib/api";
import { eventName, fmtTime, parseTime, shortDate, today } from "@/lib/format";

const diff = (e: number) => `${e > 0 ? "+" : ""}${e.toFixed(2)}`;

// Model, the team's formulas and the coach's own pick, side by side, plus the pick form and pick history.
export function CoachPanel({ athleteId, preds, view, meta, onChange }: {
  athleteId: number; preds: Predictions | null; view: CoachView; meta: Meta; onChange: () => void;
}) {
  const order = meta.events.map((e) => e.code);
  const model = new Map((preds?.predictions ?? []).map((p) => [p.event, p]));
  const upcoming = view.picks.filter((p) => !p.locked).sort((a, b) => a.race_date.localeCompare(b.race_date));
  const nextPick = new Map<string, Pick>();
  upcoming.forEach((p) => { if (!nextPick.has(p.event)) nextPick.set(p.event, p); });
  const formulaEvents = view.formulas.map((f) => f.target_event);
  const events = [...new Set([...model.keys(), ...formulaEvents, ...nextPick.keys()])]
    .filter((e) => formulaEvents.includes(e) || nextPick.has(e))
    .sort((a, b) => order.indexOf(a) - order.indexOf(b));

  return (
    <div className="panel">
      <h2>App, your formulas and your pick</h2>
      {events.length === 0 ? (
        <p className="muted small">
          Add your own conversions on the <a href="/formulas">Formulas</a> page, or lock in your own prediction for an upcoming race
          below. They show here next to the app&apos;s prediction.
        </p>
      ) : (
        <div className="table-scroll"><table>
          <thead><tr><th>Event</th><th className="num">App model</th><th>Your formulas</th><th className="num">Your pick</th></tr></thead>
          <tbody>
            {events.map((ev) => {
              const m = model.get(ev);
              const fs = view.formulas.filter((f) => f.target_event === ev);
              const p = nextPick.get(ev);
              return (
                <tr key={ev}>
                  <td><b>{eventName(ev)}</b></td>
                  <td className="num">{m ? <b>{fmtTime(m.prediction)}</b> : <span className="muted small">none</span>}</td>
                  <td className="small">
                    {fs.length === 0 ? <span className="muted">none</span> : fs.map((f) => (
                      <div key={f.formula_id} title={`${eventName(f.target_event)} = ${f.formula}`}>
                        {f.predicted !== null ? <b>{fmtTime(f.predicted)}</b> : <span className="muted">–</span>}{" "}
                        <span className="muted">{f.name}{f.source ? ` (from ${fmtTime(f.source.mark)} on ${shortDate(f.source.date)})` : f.missing ? `: ${f.missing}` : ""}</span>
                      </div>
                    ))}
                  </td>
                  <td className="num">{p ? <><b>{fmtTime(p.mark)}</b><div className="small muted">{shortDate(p.race_date)}</div></> : <span className="muted small">none</span>}</td>
                </tr>
              );
            })}
          </tbody>
        </table></div>
      )}
      <PickForm athleteId={athleteId} meta={meta} onSaved={onChange} key={athleteId} picks={view.picks} />
    </div>
  );
}

function PickForm({ athleteId, meta, onSaved, picks }: { athleteId: number; meta: Meta; onSaved: () => void; picks: Pick[] }) {
  const blank = { id: 0, event: "400m", race_date: today(), time: "", meet: "", notes: "" };
  const [f, setF] = useState(blank);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const mark = parseTime(f.time);
    if (mark === null) { setError("Enter a time like 52.31 or 2:05.4."); return; }
    setBusy(true); setError("");
    try {
      await api(f.id ? `/picks/${f.id}` : `/athletes/${athleteId}/picks`, { method: f.id ? "PUT" : "POST",
        json: { event: f.event, race_date: f.race_date, mark, meet: f.meet || null, notes: f.notes || null } });
      setF({ ...blank, event: f.event, race_date: f.race_date });
      onSaved();
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  async function remove(p: Pick) {
    if (!window.confirm(`Remove your ${eventName(p.event)} pick for ${shortDate(p.race_date)}?`)) return;
    try { await api(`/picks/${p.id}`, { method: "DELETE" }); onSaved(); } catch (err) { setError((err as Error).message); }
  }

  return (
    <>
      <h3>{f.id ? "Change your pick" : "Lock in your own prediction"}</h3>
      <form onSubmit={submit}>
        <div className="form">
          <label>Event
            <select value={f.event} onChange={(e) => setF({ ...f, event: e.target.value })}>
              {meta.events.map((ev) => <option key={ev.code} value={ev.code}>{ev.name}</option>)}
            </select>
          </label>
          <label>Race day<input type="date" value={f.race_date} min={today()} onChange={(e) => setF({ ...f, race_date: e.target.value })} required /></label>
          <label>Your pick<input value={f.time} onChange={(e) => setF({ ...f, time: e.target.value })} placeholder="51.80" required /></label>
          <label>Meet (optional)<input value={f.meet} onChange={(e) => setF({ ...f, meet: e.target.value })} /></label>
          <button disabled={busy}>{f.id ? "Save" : "Lock in"}</button>
          {f.id ? <button type="button" className="secondary" onClick={() => setF(blank)}>Cancel</button> : null}
        </div>
      </form>
      {error && <div className="err">{error}</div>}
      <p className="muted small">
        Saved with the date and time you enter it. You can change it until the race. It locks for good once the race day has passed
        or the result is logged, so the record stays honest.
      </p>
      {picks.length > 0 && (
        <div className="table-scroll"><table>
          <thead><tr><th>Race day</th><th>Event</th><th className="num">Your pick</th><th className="num">Result</th><th className="num">Difference</th><th></th></tr></thead>
          <tbody>
            {picks.map((p) => (
              <tr key={p.id}>
                <td className="nowrap">{shortDate(p.race_date)}{p.meet && <div className="small muted">{p.meet}</div>}</td>
                <td>{eventName(p.event)}</td>
                <td className="num"><b>{fmtTime(p.mark)}</b>{p.created_at && <div className="small muted" title={p.created_at}>set {new Date(p.created_at).toLocaleDateString()}{p.entered_by ? ` by ${p.entered_by}` : ""}</div>}</td>
                <td className="num">{p.result !== null ? fmtTime(p.result) : ""}</td>
                <td className="num" style={{ color: p.error !== null && p.error < 0 ? "var(--good)" : undefined }}>{p.error !== null ? diff(p.error) : ""}</td>
                <td className="small nowrap">
                  {p.locked ? <span className="muted">🔒 locked</span> : (
                    <>
                      <button className="link" onClick={() => setF({ id: p.id, event: p.event, race_date: p.race_date, time: fmtTime(p.mark), meet: p.meet ?? "", notes: p.notes ?? "" })}>Edit</button>{" · "}
                      <button className="link" onClick={() => remove(p)}>Remove</button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </>
  );
}

function tendency(bias: number): string {
  if (Math.abs(bias) < 0.005) return "no lean either way";
  return bias < 0 ? `${Math.abs(bias).toFixed(2)} faster` : `${bias.toFixed(2)} slower`;
}

// "Prediction vs result": every source scored against each race this season.
export function AccuracyTab({ rows, accuracy }: { rows: TimelineRow[]; accuracy: AccuracyRow[] }) {
  if (rows.length === 0) {
    return <p className="muted">After two races in a predicted event (or a race you made a pick or formula for), this shows what each source said before each race and how the athlete did.</p>;
  }
  const formulaCols = [...new Map(rows.flatMap((r) => r.formulas).map((f) => [f.formula_id, f.name])).entries()];
  const hasPick = rows.some((r) => r.pick);
  const cell = (p: number | null | undefined, e: number | null | undefined) => p === null || p === undefined ? <span className="muted">–</span> : (
    <>{fmtTime(p)} <span className="small" style={{ color: (e ?? 0) < 0 ? "var(--good)" : "var(--muted)" }}>({diff(e ?? 0)})</span></>
  );
  return (
    <>
      <h3 style={{ marginTop: 0 }}>How close each one has been this season</h3>
      <div className="table-scroll"><table>
        <thead><tr><th>Event</th><th>Source</th><th className="num">Races</th><th className="num">Average miss</th><th className="num">On average the athlete ran</th><th className="num">Closest</th></tr></thead>
        <tbody>
          {accuracy.map((a, i) => (
            <tr key={`${a.event}-${a.source}`}>
              <td>{i === 0 || accuracy[i - 1].event !== a.event ? <b>{eventName(a.event)}</b> : ""}</td>
              <td>{a.label}</td>
              <td className="num">{a.races}</td>
              <td className="num"><b>{a.avg_miss.toFixed(2)}</b></td>
              <td className="num small">{tendency(a.bias)}</td>
              <td className="num">{a.closest}</td>
            </tr>
          ))}
        </tbody>
      </table></div>
      <p className="muted small">Average miss: seconds away from the actual result, either way. Closest: races where it came nearest (ties count for each).</p>
      <h3>Race by race</h3>
      <div className="table-scroll"><table>
        <thead><tr><th>Date</th><th>Event</th><th className="num">Result</th><th className="num">App model</th>
          {formulaCols.map(([id, name]) => <th key={id} className="num">{name}</th>)}
          {hasPick && <th className="num">Your pick</th>}</tr></thead>
        <tbody>
          {rows.map((t, i) => (
            <tr key={i}>
              <td className="nowrap">{shortDate(t.date)}</td><td>{eventName(t.event)}</td>
              <td className="num"><b>{fmtTime(t.actual)}</b></td>
              <td className="num nowrap">{cell(t.predicted, t.error)}{t.in_range !== null && <div className="small">{t.in_range ? <span className="ok">in range</span> : <span className="muted">outside range</span>}</div>}</td>
              {formulaCols.map(([id]) => { const f = t.formulas.find((x) => x.formula_id === id); return <td key={id} className="num nowrap">{cell(f?.predicted, f?.error)}</td>; })}
              {hasPick && <td className="num nowrap">{cell(t.pick?.predicted, t.pick?.error)}</td>}
            </tr>
          ))}
        </tbody>
      </table></div>
      <p className="muted small">
        In brackets: result minus prediction (negative means faster than predicted). The app model and your formulas are replayed on the
        marks logged before each race. Your picks are exactly what you locked in.
      </p>
    </>
  );
}
