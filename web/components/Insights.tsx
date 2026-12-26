"use client";

import { Prediction, Predictions, Profile } from "@/lib/api";
import { HowItWorks } from "@/components/HowItWorks";
import { basisText } from "@/lib/basis";
import { eventName, fmtRough, fmtTime, listOf, PREDICTED_EVENTS as ORDER, shortDate, timeDiff } from "@/lib/format";

const FATIGUE = ["Fatigue 1 (Fresh)", "Fatigue 2", "Fatigue 3 (Normal)", "Fatigue 4", "Fatigue 5 (Exhausted)"];
const FATIGUE_EVENTS = ["100m", "200m", "400m"]; // the ones the Fatigue menu changes

export function PredictionsPanel({ data, seasonBests, type, setType, types, fatigue, setFatigue }: {
  data: Predictions; seasonBests: Record<string, number>; type: string; setType: (t: string) => void; types: string[];
  fatigue: number; setFatigue: (n: number) => void;
}) {
  const preds = [...data.predictions].sort((a, b) => ORDER.indexOf(a.event) - ORDER.indexOf(b.event));
  const own = preds.filter((p) => p.has_own_mark);
  const other = preds.filter((p) => !p.has_own_mark);
  const unpredicted = data.unpredicted ?? [];
  const tires = preds.some((p) => FATIGUE_EVENTS.includes(p.event));
  return (
    <div className="panel">
      <div className="row between">
        <h2 style={{ margin: 0 }}>Predicted Times</h2>
        <div className="row pred-picks">
          <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Prediction type">
            {types.map((t) => <option key={t}>{t}</option>)}
          </select>
          {tires && <select value={fatigue} onChange={(e) => setFatigue(Number(e.target.value))} aria-label="Fatigue level">
            {FATIGUE.map((label, i) => <option key={label} value={i + 1}>{label}</option>)}
          </select>}
        </div>
      </div>
      {(data.notes ?? []).map((n) => <p key={n} className="muted small">{n}</p>)}
      {preds.length === 0 ? (
        <p className="muted">Log a race in the {listOf(ORDER)} to see predictions. Each new race updates them.</p>
      ) : (
        <div className="table-scroll"><table style={{ marginTop: 10 }}>
          <thead>
            <tr><th>Event</th><th className="num">Predicted</th><th className="num">Likely Range</th><th className="num">Season Best</th><th className="hide-mobile"></th></tr>
          </thead>
          <tbody>
            {own.map((p) => <PredRow key={p.event} p={p} sb={seasonBests[p.event]} />)}
            {other.length > 0 && (
              <tr><td colSpan={5} className="muted small" style={{ paddingTop: 14 }}>Events not raced in the past year (estimated from other events, so go by the range)</td></tr>
            )}
            {other.map((p) => <PredRow key={p.event} p={p} sb={seasonBests[p.event]} />)}
          </tbody>
        </table></div>
      )}
      {unpredicted.length > 0 && (
        <p className="small" style={{ margin: "10px 0 0" }}>Gressen doesn&apos;t predict the {listOf(unpredicted.map(eventName))} yet.</p>
      )}
      {preds.length > 0 && (
        <p className="muted small" style={{ margin: "10px 0 0" }}>
          The bar is the likely range, the colored line is the predicted time and the dark line is the season best. Faster is to the
          right. About 80% of real races landed inside the likely range when Gressen was tested. These are estimates, not limits or guarantees.
          {data.workouts_estimated && " How much workouts count is an estimate too, until more races follow logged workouts."}
        </p>
      )}
      {data.errors.map((e) => <div key={e.event} className="warnbox" style={{ marginTop: 8 }}>{eventName(e.event)}: {e.message}</div>)}
    </div>
  );
}

function Inputs({ p }: { p: Prediction }) {
  return (
    <details>
      <summary>Inputs</summary>
      <ul className="small" style={{ margin: "6px 0", paddingLeft: 18 }}>
        {p.inputs_used.map((x) => <li key={x}>{x}</li>)}
      </ul>
      {Object.keys(p.equivalents).length > 0 && (
        <div className="small muted">Equivalent: {Object.entries(p.equivalents).map(([k, v]) => `${k} ${fmtTime(v)}`).join(", ")}</div>
      )}
    </details>
  );
}

const STRIP_SPAN = 0.085; // the scale runs this far either side of the predicted time

/** The likely range to scale, with the predicted time in the middle and the season best. Faster is to the right. */
function RangeStrip({ p, sb }: { p: Prediction; sb?: number }) {
  const W = 120;
  const x = (t: number) => Math.max(2, Math.min(W - 2, W / 2 + ((p.prediction - t) / p.prediction / STRIP_SPAN) * (W / 2)));
  return (
    <svg className="strip" width={W} height={16} aria-hidden>
      <rect className="strip-range" x={x(p.range_high)} y={3} width={x(p.range_low) - x(p.range_high)} height={10} />
      {sb && <rect className="strip-best" x={x(sb) - 1.5} y={3} width={3} height={10} />}
      <rect className="tg-line" x={W / 2 - 1.25} y={0} width={2.5} height={16} />
    </svg>
  );
}

function WorkoutEffect({ w }: { w: NonNullable<Prediction["workouts"]> }) {
  const reps = w.distance_m === 30 ? "flying 30s" : `${w.distance_m}s`;
  return (
    <>Workouts: {Math.abs(w.shift).toFixed(2)} {w.shift < 0 ? "faster" : "slower"} ({w.count > 1 ? "mostly " : ""}{reps} on {shortDate(w.date)})</>
  );
}

function PredRow({ p, sb }: { p: Prediction; sb?: number }) {
  return (
    <>
      <tr>
        <td><b>{eventName(p.event)}</b></td>
        {p.has_own_mark ? <td className="num"><b>{fmtTime(p.prediction)}</b></td>
          : <td className="num muted nowrap">About {fmtRough(p.prediction)}</td>}
        <td className="num range">{p.has_own_mark ? <>{fmtTime(p.range_low)}–{fmtTime(p.range_high)}</>
          : <b>{fmtRough(p.range_low)}–{fmtRough(p.range_high)}</b>}<RangeStrip p={p} sb={sb} /></td>
        <td className="num">{sb ? fmtTime(sb) : ""}</td>
        <td className="hide-mobile">
          <Inputs p={p} />
        </td>
      </tr>
      {(p.basis || p.workouts) && (
        <tr className="note-row"><td colSpan={5} className="muted small">
          {p.basis && <div>{basisText(p.basis)}</div>}
          {p.workouts && <div><WorkoutEffect w={p.workouts} /></div>}
        </td></tr>
      )}
      <tr className="show-mobile-row">
        <td colSpan={4} className="inputs-row"><Inputs p={p} /></td>
      </tr>
      {p.warnings.length > 0 && (
        <tr><td colSpan={5} style={{ borderBottom: "none", paddingTop: 0 }}>
          {p.warnings.map((w) => <div key={w} className="warnbox" style={{ marginTop: 4 }}>{w}</div>)}
        </td></tr>
      )}
    </>
  );
}

/**
 * name: whose times these are, where the page around it doesn't already say (the front page's example).
 * today: today's predicted time per event, to set beside the time that would match the other events.
 */
export function OpportunityPanel({ profile, name, today = {} }: { profile: Profile; name?: string; today?: Record<string, number> }) {
  if (!profile || !profile.limiter) {
    return (
      <div className="panel opportunity">
        <h2>Furthest Behind<span className="hide-mobile"> Other Events</span></h2>
        <p className="muted" style={{ margin: 0 }}>Log races in at least two events to compare them. Hurdles aren&apos;t compared yet.</p>
      </div>
    );
  }
  const gap = profile.events.find((r) => r.event === profile.biggest_gap);
  const max = Math.max(1.5, ...profile.events.map((r) => Math.abs(r.spreads)));
  return (
    <div className="panel opportunity">
      {name ? <>
        <h3 className="part">Furthest Behind: <span className="nowrap">{profile.limiter}</span></h3>
        <p className="who-line"><b>{name}</b></p>
      </> : <>
        <h2 style={{ marginBottom: 6 }}>Furthest Behind<span className="hide-mobile"> Other Events</span></h2>
        <div className="label">{profile.limiter}</div>
      </>}
      {name && gap ? (
        <p className="small" style={{ marginTop: 0 }}>
          Compares an athlete&apos;s best times from the past year with each other. Here, about {fmtTime(gap.expected)} in the {eventName(`${gap.event}m`)} would match the rest.
        </p>
      ) : gap ? (
        <p className="small" style={{ marginTop: 0 }}>
          The <b>{eventName(`${gap.event}m`)}</b> is the furthest behind what the athlete&apos;s{" "}
          {profile.behind === "longer" ? "longer" : profile.behind === "shorter" ? "shorter" : "other"} events suggest. About {fmtTime(gap.expected)} would match them. That
          isn&apos;t a prediction{today[`${gap.event}m`] ? <>: for a race today, Gressen predicts {fmtTime(today[`${gap.event}m`])}</> : " for the next race"}.
        </p>
      ) : null}
      <div className="table-scroll"><table>
        <thead><tr><th>Event</th><th className="num">Best</th><th className="num" title="The time that would match the athlete's other events">To Match</th><th className="num" style={{ width: "34%" }}>Gap</th></tr></thead>
        <tbody>
          {profile.events.map((r) => {
            const pct = (Math.min(Math.abs(r.spreads), max) / max) * 50;
            const behind = r.spreads > 0;
            // Red only for the event actually flagged; a small gap behind is normal and stays neutral.
            const color = !behind ? "var(--good)" : profile.biggest_gap === r.event ? "var(--bad)" : "var(--muted)";
            return (
              <tr key={r.event}>
                <td>{r.label.replace(/ \(.*\)/, "")}{profile.biggest_gap === r.event && <div><span className="badge bad-text">Biggest Gap</span></div>}</td>
                <td className="num">{fmtTime(r.mark)}</td>
                <td className="num">{fmtTime(r.expected)}</td>
                <td className="num nowrap" style={{ color }}>{timeDiff(r.gap)}
                  <span className="gapbar" title={`${Math.abs(r.spreads).toFixed(1)} typical spreads ${behind ? "behind" : "ahead"}`}>
                    <span style={{ left: behind ? `${50 - pct}%` : "50%", width: `${pct}%`, background: color }} />
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table></div>
      <HowItWorks>
        To Match is the time that would put an event level with the athlete&apos;s other events. It isn&apos;t a prediction or a limit. The bar shows how far ahead (right) or behind (left) that is. An event is
        flagged, in red, only when it is at least one typical spread behind. This compares the athlete&apos;s marks today. It
        doesn&apos;t forecast which event will improve most.
        {profile.notes.map((n) => <p key={n} style={{ margin: "6px 0 0" }}>{n}</p>)}
      </HowItWorks>
    </div>
  );
}
