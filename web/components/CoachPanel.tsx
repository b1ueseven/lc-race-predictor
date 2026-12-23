"use client";

import { useState } from "react";
import { AccuracyRow, api, CoachView, Meta, Pick, TimelineRow } from "@/lib/api";
import { HowItWorks } from "@/components/HowItWorks";
import { eventName, fmtTime, parseTime, shortDate, today, windClass } from "@/lib/format";

const diff = (e: number) => `${e > 0 ? "+" : ""}${e.toFixed(2)}`;

// The coach's own locked-in prediction for an upcoming race: the form (opened when wanted) and its history.
export function CoachPanel({ athleteId, view, meta, onChange }: {
  athleteId: number; view: CoachView; meta: Meta; onChange: () => void;
}) {
  return (
    <div className="panel">
      <PickForm athleteId={athleteId} meta={meta} onSaved={onChange} key={athleteId} picks={view.picks} />
    </div>
  );
}

const PICKS_SHOWN = 3;

function PickForm({ athleteId, meta, onSaved, picks }: { athleteId: number; meta: Meta; onSaved: () => void; picks: Pick[] }) {
  const blank = { id: 0, event: "400m", race_date: today(), time: "", meet: "", notes: "" };
  const [f, setF] = useState(blank);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const [all, setAll] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const mark = parseTime(f.time);
    if (mark === null) { setError("Enter a time like 52.31 or 2:05.4."); return; }
    setBusy(true); setError("");
    try {
      await api(f.id ? `/picks/${f.id}` : `/athletes/${athleteId}/picks`, { method: f.id ? "PUT" : "POST",
        json: { event: f.event, race_date: f.race_date, mark, meet: f.meet || null, notes: f.notes || null } });
      setF({ ...blank, event: f.event, race_date: f.race_date });
      setOpen(false);
      onSaved();
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }
  async function remove(p: Pick) {
    if (!window.confirm(`Remove your ${eventName(p.event)} prediction for ${shortDate(p.race_date)}?`)) return;
    try { await api(`/picks/${p.id}`, { method: "DELETE" }); onSaved(); } catch (err) { setError((err as Error).message); }
  }

  function close() { setF(blank); setError(""); setOpen(false); }

  return (
    <>
      <div className="row between" style={{ flexWrap: "nowrap" }}>
        <h2 style={{ margin: 0 }}>{f.id ? "Change Your Prediction" : "Your Prediction"}</h2>
        {open ? <button type="button" className="secondary" onClick={close}>Cancel</button>
          : <button type="button" onClick={() => setOpen(true)}>Add a Time</button>}
      </div>
      <p className="muted small" style={{ margin: "4px 0 0" }}>Lock in your own time for an upcoming race.</p>
      {open && (
        <form onSubmit={submit} style={{ marginTop: 12 }}>
          <div className="form two">
            <label>Event
              <select value={f.event} onChange={(e) => setF({ ...f, event: e.target.value })}>
                {meta.events.map((ev) => <option key={ev.code} value={ev.code}>{ev.name}</option>)}
              </select>
            </label>
            <label>Your Time<input value={f.time} onChange={(e) => setF({ ...f, time: e.target.value })} placeholder="51.80" required /></label>
            <label>Race Day<input type="date" value={f.race_date} min={today()} onChange={(e) => setF({ ...f, race_date: e.target.value })} required /></label>
            <label>Meet (Optional)<input value={f.meet} onChange={(e) => setF({ ...f, meet: e.target.value })} /></label>
          </div>
          <button disabled={busy} style={{ marginTop: 12 }}>{f.id ? "Save" : "Lock In"}</button>
        </form>
      )}
      {error && <div className="err" style={{ marginTop: 8 }}>{error}</div>}
      {picks.length > 0 && (
        <ul className="picks">
          {(all ? picks : picks.slice(0, PICKS_SHOWN)).map((p) => (
            <li key={p.id}>
              <div className="pick-main">
                <span>{eventName(p.event)} <b className="mono">{fmtTime(p.mark)}</b></span>
                <span className="muted small" title={p.created_at ? `Set ${new Date(p.created_at).toLocaleDateString()}${p.entered_by ? ` by ${p.entered_by}` : ""}` : undefined}>
                  {shortDate(p.race_date)}{p.meet ? ` · ${p.meet}` : ""}
                </span>
              </div>
              <div className="pick-side small">
                {p.result !== null && <span>Ran <b className={`mono ${windClass(p.result_wind) ?? ""}`}>{fmtTime(p.result)}</b>{p.error !== null && <span style={{ color: p.error < 0 ? "var(--good)" : "var(--muted)" }}> ({diff(p.error)})</span>}</span>}
                {p.locked ? (p.result === null && <span className="muted">🔒 Locked</span>) : (
                  <span className="nowrap">
                    <button className="link" onClick={() => { setOpen(true); setF({ id: p.id, event: p.event, race_date: p.race_date, time: fmtTime(p.mark), meet: p.meet ?? "", notes: p.notes ?? "" }); }}>Edit</button>{" · "}
                    <button className="link" onClick={() => remove(p)}>Remove</button>
                  </span>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      {picks.length > PICKS_SHOWN && (
        <button type="button" className="link small" onClick={() => setAll(!all)}>{all ? "Show Fewer" : `See All ${picks.length}`}</button>
      )}
      <HowItWorks>
        Your time is saved with the date you enter it, and you can change it until the race. It locks for good once the race day
        has passed or the result is logged, so the record stays honest. It&apos;s then scored next to the app&apos;s time under
        History &gt; Prediction vs Result.
      </HowItWorks>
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
    return <p className="muted">After two races in a predicted event (or a race you locked in a prediction or have a formula for), this shows what each source said before each race and how the athlete did.</p>;
  }
  const formulaCols = [...new Map(rows.flatMap((r) => r.formulas).map((f) => [f.formula_id, f.name])).entries()];
  const hasPick = rows.some((r) => r.pick);
  const cell = (p: number | null | undefined, e: number | null | undefined) => p === null || p === undefined ? <span className="muted">–</span> : (
    <>{fmtTime(p)} <span className="small" style={{ color: (e ?? 0) < 0 ? "var(--good)" : "var(--muted)" }}>({diff(e ?? 0)})</span></>
  );
  return (
    <>
      <h3 style={{ marginTop: 0 }}>How Close Each One Has Been This Season</h3>
      <div className="table-scroll"><table className="accuracy">
        <thead><tr><th>Event</th><th>Source</th><th className="num">Races</th><th className="num">Average Miss</th><th className="num"><span className="hide-mobile">On Average the </span>Athlete Ran</th><th className="num">Closest</th></tr></thead>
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
      <h3>Race by Race</h3>
      <ul className="picks show-mobile">
        {rows.map((t, i) => (
          <li key={i} className="race-sources">
            <div className="row between"><span>{eventName(t.event)} <b className={`mono ${windClass(t.wind) ?? ""}`}>{fmtTime(t.actual)}</b></span><span className="muted small">{shortDate(t.date)}</span></div>
            <div className="row between small"><span className="muted">App Model</span><span>{cell(t.predicted, t.error)}{t.in_range === false && <span className="muted"> outside range</span>}</span></div>
            {t.formulas.map((x) => <div key={x.formula_id} className="row between small"><span className="muted">{x.name}</span><span>{cell(x.predicted, x.error)}</span></div>)}
            {t.pick && <div className="row between small"><span className="muted">Your Prediction</span><span>{cell(t.pick.predicted, t.pick.error)}</span></div>}
          </li>
        ))}
      </ul>
      <div className="table-scroll hide-mobile"><table>
        <thead><tr><th>Date</th><th>Event</th><th className="num">Result</th><th className="num">App Model</th>
          {formulaCols.map(([id, name]) => <th key={id} className="num">{name}</th>)}
          {hasPick && <th className="num">Your Prediction</th>}</tr></thead>
        <tbody>
          {rows.map((t, i) => (
            <tr key={i}>
              <td className="nowrap">{shortDate(t.date)}</td><td>{eventName(t.event)}</td>
              <td className="num"><b className={windClass(t.wind)}>{fmtTime(t.actual)}</b></td>
              <td className="num nowrap">{cell(t.predicted, t.error)}{t.in_range !== null && <div className="small">{t.in_range ? <span className="ok">in range</span> : <span className="muted">outside range</span>}</div>}</td>
              {formulaCols.map(([id]) => { const f = t.formulas.find((x) => x.formula_id === id); return <td key={id} className="num nowrap">{cell(f?.predicted, f?.error)}</td>; })}
              {hasPick && <td className="num nowrap">{cell(t.pick?.predicted, t.pick?.error)}</td>}
            </tr>
          ))}
        </tbody>
      </table></div>
      <p className="muted small">
        In brackets: result minus prediction (negative means faster than predicted). The app model and your formulas are replayed on the
        marks logged before each race. Your predictions are exactly what you locked in.
      </p>
    </>
  );
}
