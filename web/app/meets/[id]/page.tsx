"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { HowItWorks } from "@/components/HowItWorks";
import { PageTop } from "@/components/PageTop";
import Shell from "@/components/Shell";
import { PrBadge, PrCount, prGain } from "@/components/Pr";
import { ResultStrip } from "@/components/ResultStrip";
import { MeetFields, MeetForm } from "@/components/MeetFields";
import { api, Candidate, MeetEntryRow, MeetPlan, Meta, RelayTeam } from "@/lib/api";
import { tooClose } from "@/lib/close";
import { eventName, fmtRough, fmtTime, listOf, parseTime, PREDICTED_EVENTS, progressLink, sexLabel, timeDiff, usDate, WIND_EVENTS, windClass } from "@/lib/format";

const RELAYS = ["4x100", "4x200", "4x400", "4x800"];
type Sex = "M" | "F";

/** The app's time. A past race leaves the range out, since Vs Predicted gives it when the result fell outside. */
function Predicted({ r, event, range = true }: { r: Candidate; event: string; range?: boolean }) {
  if (r.predicted !== null && range && !r.has_own_mark) { // from other events only, so the range leads
    return (
      <>
        <b className="nowrap">{fmtRough(r.range_low)}–{fmtRough(r.range_high)}</b>
        <div className="small muted nowrap">About {fmtRough(r.predicted)}</div>
      </>
    );
  }
  if (r.predicted !== null) {
    return (
      <>
        <b>{fmtTime(r.predicted)}</b>
        {range && <div className="small muted nowrap">{fmtTime(r.range_low)}–{fmtTime(r.range_high)}</div>}
      </>
    );
  }
  return <span className="small muted">{PREDICTED_EVENTS.includes(event) ? "No Prediction Yet" : "–"}</span>;
}

function EventsBadge({ n, limit }: { n: number; limit: number | null }) {
  const over = limit !== null && n > limit;
  if (n < 2 && !over) return null;
  return (
    <span className={`badge ${over ? "warn" : "grey"} sb`} title={`Individual events and relays at this meet${limit !== null ? ` (limit ${limit})` : ""}`}>
      {n} {n === 1 ? "Event" : "Events"}{over && ` · Limit ${limit}`}
    </span>
  );
}

/** Everyone over the team's event limit, with what they're in. A warning only: relay alternates may be listed and not run. */
function OverLimit({ plan }: { plan: MeetPlan }) {
  if (!plan.upcoming || !plan.over_limit.length) return null;
  const n = plan.over_limit.length;
  return (
    <div className="warnbox" role="status">
      <b>{n} {n === 1 ? "athlete is" : "athletes are"} over the {plan.event_limit}-event limit</b>
      <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
        {plan.over_limit.map((a) => <li key={a.athlete_id}><b>{a.name}</b> ({a.events.length}): {a.events.join(", ")}</li>)}
      </ul>
    </div>
  );
}

/** In Edit Meet, though it belongs to the team, so it says so. */
function EventLimit({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const choices = Array.from(new Set(["1", "2", "3", "4", "5", "6", ...(value ? [value] : [])]));
  return (
    <div className="form" style={{ marginTop: 12 }}>
      <label className="wide">Event Limit Per Athlete
        <select value={value} onChange={(e) => onChange(e.target.value)}>
          {choices.map((c) => <option key={c} value={c}>{c}</option>)}
          <option value="">No Limit</option>
        </select>
      </label>
      <span className="muted small wide">Individual events and relays together. Applies to all of your team&apos;s meets. WIAA allows 4.</span>
    </div>
  );
}

type Filled = { at_limit: string[]; event_limit: number | null };
/** Who "fill fastest" left off because they were already at the limit. */
const passedOver = (f: Filled) => (f.at_limit.length
  ? `Left off, already in ${f.event_limit} ${f.event_limit === 1 ? "event" : "events"}: ${f.at_limit.join(", ")}.` : "");

// ---- entries -------------------------------------------------------------------

const groupKey = (event: string, sex: Sex) => `${event}|${sex}`;

/** Opened from the top of the meet; starts open on a meet with no entries yet. */
function AddEntries({ plan, meta, onAdded }: { plan: MeetPlan; meta: Meta; onAdded: (key: string) => void }) {
  const [open, setOpen] = useState(plan.upcoming && plan.entries.length === 0);
  return (
    <div className="panel">
      <button className="collapse-head" aria-expanded={open} onClick={() => setOpen(!open)}>
        <h2 style={{ margin: 0, flex: 1 }}>Add Entries</h2>
        <span className="chevron" aria-hidden />
      </button>
      <p className="muted small" style={{ margin: "6px 0 0" }}>Pick an event, then tick who to enter.</p>
      {open && <div style={{ marginTop: 14 }}><EntryPicker plan={plan} meta={meta} onAdded={onAdded} /></div>}
    </div>
  );
}

function EntryPicker({ plan, meta, onAdded }: { plan: MeetPlan; meta: Meta; onAdded: (key: string) => void }) {
  const [event, setEvent] = useState("400m");
  const [sex, setSex] = useState<Sex>("M");
  const [rows, setRows] = useState<Candidate[] | null>(null);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [error, setError] = useState("");
  const [q, setQ] = useState("");

  const load = useCallback(() => {
    setRows(null); setError("");
    api<Candidate[]>(`/meets/${plan.id}/candidates?event=${encodeURIComponent(event)}&sex=${sex}`)
      .then(setRows).catch((e) => setError(e.message));
  }, [plan.id, event, sex]);
  useEffect(() => { load(); setPicked(new Set()); }, [load]);

  async function add() {
    setError("");
    try {
      await api(`/meets/${plan.id}/entries`, { method: "POST", json: { event, athlete_ids: Array.from(picked) } });
      setPicked(new Set()); load(); onAdded(groupKey(event, sex));
    } catch (e) { setError((e as Error).message); }
  }
  const toggle = (id: number) => {
    const next = new Set(picked);
    if (next.has(id)) next.delete(id); else next.add(id);
    setPicked(next);
  };
  // Events each athlete is already in at this meet, to flag anyone at the limit before they're added.
  const inEvents = new Map<number, number>();
  for (const r of [...plan.entries, ...plan.relay_teams.flatMap((t) => t.legs)]) if (r) inEvents.set(r.athlete_id, r.events_at_meet);
  const atLimit = (id: number) => plan.event_limit !== null && (inEvents.get(id) ?? 0) >= plan.event_limit;
  const shown = (rows ?? []).filter((r) => !q || r.name.toLowerCase().includes(q.toLowerCase()));
  const events = meta.events.filter((e) => !(plan.venue === "outdoor" && ["55m", "60m", "55mH", "60mH"].includes(e.code)));

  return (
    <>
      <div className="row control-row">
        <select value={event} onChange={(e) => setEvent(e.target.value)} aria-label="Event" style={{ width: "auto" }}>
          {events.map((ev) => <option key={ev.code} value={ev.code}>{eventName(ev.code)}</option>)}
        </select>
        <div className="tabs">
          {(["M", "F"] as Sex[]).map((s) => (
            <button key={s} type="button" className={sex === s ? "active" : undefined} onClick={() => setSex(s)}>{sexLabel(s)}</button>
          ))}
        </div>
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search Athletes" style={{ width: 180 }} />
      </div>
      <p className="muted small">{PREDICTED_EVENTS.includes(event)
        ? "Fastest predicted first. The times are estimates, so a close order can flip on race day."
        : `Gressen doesn't predict the ${eventName(event)} yet, so these are ranked by season best.`}</p>
      {!rows ? (error ? <LoadError error={error} onRetry={load} /> : <p className="muted">Loading…</p>) : (
        <div className="table-scroll" style={{ maxHeight: 380, overflowY: "auto" }}><table>
          <thead><tr><th></th><th>Athlete</th><th className="num">Predicted</th><th className="num">Season Best</th><th className="num hide-mobile">Best (Past Year)</th></tr></thead>
          <tbody>
            {shown.map((r) => (
              <tr key={r.athlete_id} style={{ opacity: r.entered ? 0.5 : 1, cursor: r.entered ? undefined : "pointer" }}
                  onClick={() => !r.entered && toggle(r.athlete_id)}>
                <td><input type="checkbox" checked={r.entered || picked.has(r.athlete_id)} disabled={r.entered} readOnly style={{ width: "auto" }}
                           aria-label={`Enter ${r.name}`} /></td>
                <td>{r.name}{r.entered && <span className="badge grey sb">Entered</span>}
                  {!r.entered && atLimit(r.athlete_id) && <span className="badge warn sb">Already in {inEvents.get(r.athlete_id)} {inEvents.get(r.athlete_id) === 1 ? "Event" : "Events"}</span>}
                  {r.event_group && <div className="small muted">{r.event_group}{r.grad_year ? ` · ${r.grad_year}` : ""}</div>}</td>
                <td className="num"><Predicted r={r} event={event} /></td>
                <td className="num">{fmtTime(r.season_best)}</td>
                <td className="num hide-mobile">{fmtTime(r.year_best)}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
      <div className="row" style={{ marginTop: 12 }}>
        <button disabled={!picked.size} onClick={add}>Add {picked.size || ""} to {eventName(event)}</button>
      </div>
      {error && rows && <p className="err">{error}</p>}
    </>
  );
}

function PickCell({ plan, r, onSaved }: { plan: MeetPlan; r: MeetEntryRow; onSaved: () => void }) {
  const [text, setText] = useState(r.pick ? fmtTime(r.pick.mark) : "");
  const [error, setError] = useState("");
  const locked = !plan.upcoming || r.pick?.locked || r.result !== null; // a result closes it, even on meet day
  if (locked) return <>{r.pick ? <b>{fmtTime(r.pick.mark)}</b> : <span className="muted small">–</span>}</>;
  async function save() {
    setError("");
    const mark = parseTime(text);
    if (mark === null) { setError("Enter a time, e.g. 52.31"); return; }
    try {
      const body = { event: r.event, race_date: plan.date, mark, meet: plan.name };
      if (r.pick) await api(`/picks/${r.pick.id}`, { method: "PUT", json: body });
      else await api(`/athletes/${r.athlete_id}/picks`, { method: "POST", json: body });
      onSaved();
    } catch (e) { setError((e as Error).message); }
  }
  const changed = r.pick ? parseTime(text) !== r.pick.mark : text.trim() !== "";
  return (
    <div className="row" style={{ gap: 6, justifyContent: "flex-end", flexWrap: "nowrap" }}>
      <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Time" className="pick-time"
             aria-label={`Your prediction for ${r.name}`} onKeyDown={(e) => e.key === "Enter" && save()} />
      {changed && <button className="secondary" onClick={save}>{r.pick ? "Save" : "Lock In"}</button>}
      {error && <div className="err small">{error}</div>}
    </div>
  );
}

/** A result from the meet, or a box to enter the missing one. Saving logs it as a race on the athlete's page. */
function ResultCell({ plan, r, onSaved }: { plan: MeetPlan; r: MeetEntryRow; onSaved: () => void }) {
  const [text, setText] = useState("");
  const [hand, setHand] = useState(false);
  const [wind, setWind] = useState(""); // optional, outdoor sprints only
  const showWind = plan.venue === "outdoor" && WIND_EVENTS.includes(r.event);
  const [busy, setBusy] = useState(false);
  const [savedId, setSavedId] = useState<number | null>(null); // just entered here, so it can be undone here
  const [error, setError] = useState("");

  async function save() {
    if (busy) return;
    const mark = parseTime(text);
    if (mark === null) { setError("Enter a time, e.g. 52.31"); return; }
    const w = showWind && wind.trim() !== "" ? Number(wind) : null;
    if (w !== null && !(Math.abs(w) <= 20)) { setError("Enter wind like +1.2 or -0.5"); return; }
    setBusy(true); setError("");
    try {
      const saved = await api<{ mark: { id: number } }>(`/athletes/${r.athlete_id}/marks`, { method: "POST",
        json: { date: plan.date, event: r.event, mark, kind: "race", venue: plan.venue, hand_timed: hand, wind: w, meet: plan.name } });
      setSavedId(saved.mark.id); setText(""); setHand(false); setWind("");
      onSaved();
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  async function undo() {
    if (savedId === null || busy) return;
    setBusy(true); setError("");
    try { await api(`/marks/${savedId}`, { method: "DELETE" }); setSavedId(null); onSaved(); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  if (r.result !== null) {
    return (
      <>
        <b className={windClass(r.result_wind)}>{fmtTime(r.result)}</b>{r.pr && <PrBadge pop={savedId !== null} />}
        {r.pr_gain !== null && <div className="small good-text nowrap">{prGain(r.pr_gain)} faster</div>}
        {savedId !== null && <div><button type="button" className="link small" disabled={busy} onClick={undo}>Undo</button></div>}
        {error && <div className="err small">{error}</div>}
      </>
    );
  }
  return (
    <div className="result-entry">
      <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Result" className="pick-time"
             aria-label={`Result for ${r.name}`} onKeyDown={(e) => e.key === "Enter" && save()} />
      {text.trim() !== "" && (
        <>
          {showWind && <input value={wind} onChange={(e) => setWind(e.target.value)} placeholder="Wind" className="pick-time wind-box"
                              aria-label={`Wind for ${r.name}, optional`} onKeyDown={(e) => e.key === "Enter" && save()} />}
          <label className="check small"><input type="checkbox" checked={hand} onChange={(e) => setHand(e.target.checked)} />Hand</label>
          <button type="button" className="secondary" disabled={busy} onClick={save}>Save</button>
        </>
      )}
      {error && <div className="err small">{error}</div>}
    </div>
  );
}

/** How the meet went, from the results logged so far. */
function MeetSummaryBar({ plan, onEnter }: { plan: MeetPlan; onEnter: () => void }) {
  const ran = plan.entries.filter((r) => r.result !== null);
  const judged = ran.filter((r) => r.error !== null);
  const prs = ran.filter((r) => r.pr);
  const missing = plan.entries.length - ran.length;
  if (!plan.entries.length) return null;
  return (
    <>
    <div className="panel">
      <h2>How They Did</h2>
      <div className="progress-stats meet-stats">
        <div className="stat-block">
          <div className="stat-label">Results In</div>
          <div className="stat-value">{ran.length} of {plan.entries.length}</div>
          <div className="stat-sub">{missing ? <button type="button" className="link small" onClick={onEnter}>Enter {missing} Missing</button> : "All entered"}</div>
        </div>
        <div className="stat-block">
          <div className="stat-label">PRs</div>
          <div className={`stat-value${prs.length ? " good" : ""}`}>{prs.length}</div>
          <div className="stat-sub">Beat every earlier race</div>
        </div>
        <div className="stat-block">
          <div className="stat-label">Faster Than Predicted</div>
          <div className="stat-value">{judged.length ? `${judged.filter((r) => (r.error ?? 0) < 0).length} of ${judged.length}` : "–"}</div>
          <div className="stat-sub">Beat the predicted time</div>
        </div>
        <div className="stat-block">
          <div className="stat-label">In Range</div>
          <div className="stat-value">{judged.length ? `${judged.filter((r) => r.in_range).length} of ${judged.length}` : "–"}</div>
          <div className="stat-sub">Inside the likely range</div>
        </div>
      </div>
    </div>
    <MeetPrs rows={prs} />
    </>
  );
}

const PRS_SHOWN = 6;

/** Everyone who set a PR at the meet, biggest improvement for the distance first. */
function MeetPrs({ rows }: { rows: MeetEntryRow[] }) {
  const [all, setAll] = useState(false);
  if (!rows.length) return null;
  const size = (r: MeetEntryRow) => (r.pr_gain ?? 0) / (r.result ?? 1);
  const ranked = [...rows].sort((a, b) => size(b) - size(a));
  return (
    <div className="panel meet-prs">
      <h2>New PRs</h2>
      <ul>
        {(all ? ranked : ranked.slice(0, PRS_SHOWN)).map((r) => (
          <li key={r.id}>
            <Link prefetch={false} href={progressLink(r.athlete_id, r.event)}>
              <span className="meet-pr-who"><b>{r.name}</b><span className="muted small">{eventName(r.event)}</span></span>
              <span className="meet-pr-time"><b className={windClass(r.result_wind)}>{fmtTime(r.result)}</b><span className="good-text small">{prGain(r.pr_gain ?? 0)} faster</span></span>
            </Link>
          </li>
        ))}
      </ul>
      {rows.length > PRS_SHOWN && (
        <button type="button" className="link small see-all" aria-expanded={all} onClick={() => setAll(!all)}>{all ? "Show Fewer" : `See All ${rows.length}`}</button>
      )}
    </div>
  );
}

/** Raced events rank by result, with missing results after them. */
const byResult = (a: MeetEntryRow, b: MeetEntryRow) => (a.result ?? Infinity) - (b.result ?? Infinity) || 0;

const PREVIEW = 3;

function Entries({ plan, reload, open, setOpen }: {
  plan: MeetPlan; reload: () => void; open: Set<string>; setOpen: (s: Set<string>) => void;
}) {
  const raced = plan.date <= plan.today; // from meet day on, results lead
  const groups = useMemo(() => {
    const out: { key: string; event: string; sex: Sex; rows: MeetEntryRow[] }[] = [];
    for (const r of plan.entries) {
      const key = groupKey(r.event, r.sex);
      let g = out.find((x) => x.key === key);
      if (!g) { g = { key, event: r.event, sex: r.sex, rows: [] }; out.push(g); }
      g.rows.push(r);
    }
    if (raced) for (const g of out) g.rows = [...g.rows].sort((a, b) => (a.result === null && b.result === null ? 0 : byResult(a, b)));
    return out;
  }, [plan.entries, raced]);

  async function remove(r: MeetEntryRow) {
    await api(`/meets/${plan.id}/entries/${r.id}`, { method: "DELETE" });
    reload();
  }
  if (!groups.length) return <div className="panel"><h2>Entries</h2><p className="muted">No entries yet. Add athletes {raced && !plan.upcoming ? "below" : "above"}.</p></div>;
  const allOpen = groups.every((g) => open.has(g.key));
  const toggle = (key: string) => {
    const next = new Set(open);
    if (!next.delete(key)) next.add(key);
    setOpen(next);
  };
  return (
    <div className="panel events">
      <div className="row between" style={{ flexWrap: "nowrap" }}>
        <h2 style={{ margin: 0 }}>{raced ? "Results by Event" : "Entries by Event"}</h2>
        <button type="button" className="link small" onClick={() => setOpen(allOpen ? new Set() : new Set(groups.map((g) => g.key)))}>
          {allOpen ? "Close All" : "Open All"}
        </button>
      </div>
      {!raced && (
        <p className="muted small" style={{ margin: "6px 0 0" }}>
          Predicted times are estimates to plan with. Who runs is your call.
          {plan.championship && <> The 100m, 200m and 400m assume a rested, peaked race, and how much that helps is an estimate too.</>}
        </p>
      )}
      {groups.map((g) => (
        <section className="event-group" key={g.key}>
          <button className="collapse-head" aria-expanded={open.has(g.key)} onClick={() => toggle(g.key)}>
            <h2 className="part" style={{ margin: 0 }}>{sexLabel(g.sex)} {eventName(g.event)} <span className="muted small">({g.rows.length})</span>{raced && <PrCount n={g.rows.filter((r) => r.pr).length} />}</h2>
            <span className="muted small event-preview">
              {!open.has(g.key) && g.rows.slice(0, PREVIEW).map((r) => {
                if (raced) return <span key={r.id}>{r.name}{r.result !== null && <> <b className={windClass(r.result_wind)}>{fmtTime(r.result)}</b></>}</span>;
                // Times that aren't predictions say so, since they sit in one list with the ones that are.
                const [kind, t] = r.predicted !== null ? [r.has_own_mark ? "" : "About ", r.predicted]
                  : r.season_best !== null ? ["SB ", r.season_best] : ["Best ", r.year_best];
                return <span key={r.id}>{r.name}{t !== null && <> {kind}<b>{kind === "About " ? fmtRough(t) : fmtTime(t)}</b></>}</span>;
              })}
            </span>
            <span className="chevron" aria-hidden />
          </button>
          {raced && <ResultStrip rows={g.rows} />}
          {/* Hidden, not removed, so a time being typed survives closing the event. */}
          <div hidden={!open.has(g.key)}>
          {!PREDICTED_EVENTS.includes(g.event) && <p className="muted small" style={{ margin: "6px 0 0" }}>Gressen doesn&apos;t predict the {eventName(g.event)} yet{raced ? "" : ", so these are ranked by season best"}.</p>}
          {!raced && g.rows.some((r, i) => i > 0 && tooClose(g.rows[i - 1], r)) && (
            <p className="muted small close-key"><span className="close-link" aria-hidden />Too close to call: joined athletes could easily finish the other way around.</p>
          )}
          <div className="table-scroll" style={{ marginTop: 6 }}><table>
            <thead><tr>
              <th className={raced ? "hide-mobile" : undefined}>#</th><th>Athlete</th>
              {raced && <><th className="num">Result</th><th className={`num${plan.upcoming ? " hide-mobile" : ""}`}>Vs. Predicted</th></>}
              <th className={`num${raced ? " hide-mobile" : ""}`}>Predicted</th><th className={`num${raced && !plan.upcoming ? " hide-mobile" : ""}`}>Your Prediction</th>
              {!raced && <><th className="num hide-mobile">Season Best</th><th className="num hide-mobile">Best (Past Year)</th></>}
              <th></th>
            </tr></thead>
            <tbody>
              {g.rows.map((r, i) => (
                <tr key={r.id} className={raced && r.pr ? "pr-row" : undefined}>
                  <td className={`muted rank${raced ? " hide-mobile" : ""}`}>{i + 1}
                    {!raced && i > 0 && tooClose(g.rows[i - 1], r) && <span className="close-link" role="img" aria-label={`Too close to call with ${g.rows[i - 1].name}`} />}
                  </td>
                  <td className="lead">
                    <Link prefetch={false} href={`/athletes/${r.athlete_id}`}>{r.name}</Link>{!raced && <EventsBadge n={r.events_at_meet} limit={plan.event_limit} />}
                    {raced && (
                      <div className="show-mobile small muted">
                        {r.predicted !== null && <>Predicted {fmtTime(r.predicted)}{plan.upcoming && r.error !== null && ` · ${timeDiff(r.error)}`}</>}
                        {!plan.upcoming && r.pick && <div>Yours {fmtTime(r.pick.mark)}</div>}
                      </div>
                    )}
                  </td>
                  {raced && <>
                    <td className="num result-cell"><ResultCell plan={plan} r={r} onSaved={reload} /></td>
                    <td className={`num${plan.upcoming ? " hide-mobile" : ""}`} style={{ color: r.error !== null && r.error < 0 ? "var(--good)" : undefined }}>
                      {r.error !== null ? timeDiff(r.error) : ""}
                      {r.in_range === false && <div className="small muted">Outside {fmtTime(r.range_low)}–{fmtTime(r.range_high)}</div>}
                    </td>
                  </>}
                  <td className={`num${raced ? " hide-mobile" : ""}`}><Predicted r={r} event={g.event} range={!raced} /></td>
                  <td className={`num${raced && !plan.upcoming ? " hide-mobile" : ""}`}><PickCell key={`${r.id}-${r.pick?.mark}`} plan={plan} r={r} onSaved={reload} /></td>
                  {!raced && <><td className="num hide-mobile">{fmtTime(r.season_best)}</td><td className="num hide-mobile">{fmtTime(r.year_best)}</td></>}
                  <td><button className="link small" onClick={() => remove(r)} aria-label={`Remove ${r.name}`}>
                    <span className="hide-mobile">Remove</span><span className="show-mobile-inline remove-x" aria-hidden>✕</span>
                  </button></td>
                </tr>
              ))}
            </tbody>
          </table></div>
          </div>
        </section>
      ))}
    </div>
  );
}

// ---- relays --------------------------------------------------------------------

const CLOSE_SHOWN = 3;

/** Athletes left off a full relay who have raced the leg distance and whose predicted time is too close to its slowest leg's to call. */
function closeToLegs(plan: MeetPlan, team: RelayTeam, options: Candidate[]) {
  const legs = team.legs.filter((l) => l !== null && l.predicted !== null) as Candidate[];
  if (!plan.upcoming || legs.length < 4) return null;
  const last = legs.reduce((a, b) => (b.predicted! > a.predicted! ? b : a));
  const running = new Set(plan.relay_teams.filter((t) => t.relay === team.relay && t.sex === team.sex)
    .flatMap((t) => t.legs.map((l) => l?.athlete_id)));
  const names = options.filter((o) => !running.has(o.athlete_id) && o.has_own_mark && tooClose(o, last))
    .map((o) => o.name);
  return names.length ? { last: last.name, names } : null;
}

function RelayCard({ plan, team, options, reload, open, onToggle }: {
  plan: MeetPlan; team: RelayTeam; options: Candidate[]; reload: () => void; open: boolean; onToggle: () => void;
}) {
  const [skip, setSkip] = useState(false);
  const [start, setStart] = useState(String(team.running_start));
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const ids = team.legs.map((l) => (l ? l.athlete_id : null));

  async function call(fn: () => Promise<unknown>) {
    setError(""); setNote("");
    try { await fn(); reload(); } catch (e) { setError((e as Error).message); }
  }
  const fill = () => call(async () => {
    setNote(passedOver(await api<Filled>(`/meets/${plan.id}/relays/${team.id}/fill?skip_other_relays=${skip}`, { method: "POST" })));
  });
  const setLeg = (i: number, value: string) => {
    const next = [...ids];
    const id = value ? Number(value) : null;
    const j = id !== null ? next.indexOf(id) : -1;
    if (j >= 0) next[j] = next[i]; // picking someone already on the relay swaps the two legs
    next[i] = id;
    call(() => api(`/meets/${plan.id}/relays/${team.id}`, { method: "PATCH", json: { legs: next } }));
  };
  const move = (i: number, d: number) => {
    const next = [...ids];
    [next[i], next[i + d]] = [next[i + d], next[i]];
    call(() => api(`/meets/${plan.id}/relays/${team.id}`, { method: "PATCH", json: { legs: next } }));
  };
  const saveStart = () => {
    const v = Number(start);
    if (start.trim() === "" || !(v >= -10 && v <= 5)) { setError("Legs 2–4 adjustment must be -10 to 5 seconds."); return; }
    if (v !== team.running_start) call(() => api(`/meets/${plan.id}/relays/${team.id}`, { method: "PATCH", json: { running_start: v } }));
  };
  const removeRelay = () => {
    if (window.confirm(`Remove the ${sexLabel(team.sex)} ${team.relay} ${team.squad}?`)) {
      call(() => api(`/meets/${plan.id}/relays/${team.id}`, { method: "DELETE" }));
    }
  };
  // The legs already set come from the meet itself, so names show before (and whether or not) the ranked list has them.
  const usable: Candidate[] = options.filter((o) => o.predicted !== null || o.season_best !== null || o.year_best !== null);
  for (const l of team.legs) if (l && !usable.some((o) => o.athlete_id === l.athlete_id)) usable.push(l);

  const close = closeToLegs(plan, team, options);

  return (
    <section className="event-group">
      <button className="collapse-head" aria-expanded={open} onClick={onToggle}>
        <h2 className="part" style={{ margin: 0 }}>{sexLabel(team.sex)} {team.relay} {team.squad}</h2>
        <span className="muted small event-preview relay-names">{team.legs.map((l) => l?.name ?? "Open Leg").join(", ")}</span>
        <b className="relay-time">{team.estimate !== null ? fmtTime(team.estimate) : "–"}</b>
        <span className="chevron" aria-hidden />
      </button>
      {open && <>
      {team.estimate === null && <p className="muted small" style={{ margin: "6px 0 0" }}>Fill all 4 legs for an estimated time.</p>}
      <div className="table-scroll" style={{ marginTop: 6 }}><table className="relay-table">
        <thead><tr><th>Leg</th><th>Athlete</th><th className="num hide-mobile">Open {eventName(team.leg_event)}</th><th className="num">Leg Estimate</th><th className="num hide-mobile">Last Relay Split</th><th></th></tr></thead>
        <tbody>
          {team.legs.map((l, i) => (
            <tr key={i}>
              <td className="muted">{i + 1}</td>
              <td className="leg-name">
                <select value={l ? String(l.athlete_id) : ""} onChange={(e) => setLeg(i, e.target.value)} aria-label={`Leg ${i + 1}`}>
                  <option value="">Open Leg</option>
                  {usable.map((o) => (
                    <option key={o.athlete_id} value={o.athlete_id}>
                      {o.name} · {fmtTime(o.predicted ?? o.season_best ?? o.year_best)}
                    </option>
                  ))}
                </select>
                {l && <EventsBadge n={l.events_at_meet} limit={plan.event_limit} />}
              </td>
              <td className="num hide-mobile">{l ? (l.predicted !== null ? fmtTime(l.predicted) : <span className="small muted">Best {fmtTime(l.season_best ?? l.year_best)}</span>) : ""}</td>
              <td className="num">{l?.leg_estimate !== null && l ? <b>{fmtTime(l.leg_estimate)}</b> : ""}</td>
              <td className="num hide-mobile">{l?.last_split ? <>{fmtTime(l.last_split.mark)}<div className="small muted">{usDate(l.last_split.date)}</div></> : ""}</td>
              <td><div className="movers">
                <button type="button" className="secondary" disabled={i === 0} onClick={() => move(i, -1)} aria-label={`Move leg ${i + 1} up`}>↑</button>
                <button type="button" className="secondary" disabled={i === 3} onClick={() => move(i, 1)} aria-label={`Move leg ${i + 1} down`}>↓</button>
              </div></td>
            </tr>
          ))}
        </tbody>
      </table></div>
      {close && (
        <p className="small" style={{ margin: "10px 0 0" }}>
          <b>Too close to call:</b> {listOf([...close.names.slice(0, CLOSE_SHOWN), ...(close.names.length > CLOSE_SHOWN ? [`${close.names.length - CLOSE_SHOWN} more`] : [])], "and")}{" "}
          could run as fast as {close.last}, the slowest leg here. Who runs is your call.
        </p>
      )}
      <div className="row" style={{ marginTop: 12 }}>
        <button className="secondary" onClick={fill}>
          Fill Fastest 4
        </button>
        <label className="check small">
          <input type="checkbox" checked={skip} onChange={(e) => setSkip(e.target.checked)} style={{ width: "auto" }} />
          Skip Athletes on Other Relays
        </label>
        <span className="spacer" />
        <label className="inline small" title="Seconds taken off each of legs 2 to 4 for the running start. Negative adds time.">Legs 2–4 Faster By (Sec)
          <input value={start} onChange={(e) => setStart(e.target.value)} onBlur={saveStart} onKeyDown={(e) => e.key === "Enter" && saveStart()}
                 inputMode="decimal" style={{ width: 60 }} />
        </label>
        <button className="link small" onClick={removeRelay}>Remove Relay</button>
      </div>
      {note && <p className="muted small" style={{ marginBottom: 0 }}>{note}</p>}
      {error && <p className="err">{error}</p>}
      </>}
    </section>
  );
}

function Relays({ plan, reload, open, setOpen }: {
  plan: MeetPlan; reload: () => void; open: Set<number>; setOpen: (s: Set<number>) => void;
}) {
  const allOpen = plan.relay_teams.every((t) => open.has(t.id));
  const toggle = (id: number) => {
    const next = new Set(open);
    if (!next.delete(id)) next.add(id);
    setOpen(next);
  };
  const [relay, setRelay] = useState("4x100");
  const [sex, setSex] = useState<Sex>("M");
  const [squad, setSquad] = useState("A");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [options, setOptions] = useState<Record<string, Candidate[]>>({});
  const [legsError, setLegsError] = useState(""); // the leg menus didn't load

  const needed = useMemo(() => Array.from(new Set(plan.relay_teams.map((t) => `${t.leg_event}|${t.sex}`))), [plan.relay_teams]);
  const neededKey = needed.join(",");
  useEffect(() => {
    // Ranked leg options for each relay distance and team (refreshed with the plan).
    Promise.all(needed.map((k) => {
      const [ev, s] = k.split("|");
      return api<Candidate[]>(`/meets/${plan.id}/candidates?event=${ev}&sex=${s}`).then((rows) => [k, rows] as const);
    })).then((pairs) => { setOptions(Object.fromEntries(pairs)); setLegsError(""); }).catch((e) => setLegsError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan.id, neededKey]);

  async function add(e: React.FormEvent) {
    e.preventDefault(); setError(""); setNote("");
    try {
      const r = await api<{ id: number }>(`/meets/${plan.id}/relays`, { method: "POST", json: { relay, sex, squad } });
      setNote(passedOver(await api<Filled>(`/meets/${plan.id}/relays/${r.id}/fill`, { method: "POST" })));
      setOpen(new Set(open).add(r.id));
      reload();
    } catch (err) { setError((err as Error).message); }
  }

  return (
    <div className="stack">
      <form className="panel" onSubmit={add}>
        <h2>Add a Relay</h2>
        <div className="row control-row">
          <select value={relay} onChange={(e) => setRelay(e.target.value)} style={{ width: "auto" }} aria-label="Relay">
            {RELAYS.map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
          <div className="tabs">
            {(["M", "F"] as Sex[]).map((s) => (
              <button key={s} type="button" className={sex === s ? "active" : undefined} onClick={() => setSex(s)}>{sexLabel(s)}</button>
            ))}
          </div>
          <label className="inline small">Team
            <select value={squad} onChange={(e) => setSquad(e.target.value)} style={{ width: "auto" }}>
              {["A", "B", "C", "D"].map((s) => <option key={s}>{s}</option>)}
            </select>
          </label>
          <button>Add and Fill Fastest</button>
        </div>
        {error && <p className="err">{error}</p>}
        {legsError && <LoadError error={legsError} />}
        {note && <p className="small">{note}</p>}
        <p className="muted small" style={{ margin: "10px 0 0" }}>Fills the four fastest predicted legs. Who runs and the order are yours to change.</p>
        <HowItWorks>
          Legs are filled with the fastest predicted athletes in the leg distance, fastest first, skipping anyone already on
          another team in the same relay{plan.event_limit !== null && ` or already in ${plan.event_limit} other ${plan.event_limit === 1 ? "event" : "events"}`}. Change any leg or move it up and down. The estimate takes
          an allowance for the running start off legs 2 to 4: {Object.entries(plan.relay_defaults).map(([k, v]) => `${k} ${v > 0 ? "" : "+"}${Math.abs(v)}s`).join(", ")} per leg.
          These are medians from high school crews in our data (the 4x800 is slower than open 800s, so it adds time). Change it per relay to match your team.
        </HowItWorks>
      </form>
      {plan.relay_teams.length > 0 && (
        <div className="panel events">
          <div className="row between" style={{ flexWrap: "nowrap" }}>
            <h2 style={{ margin: 0 }}>Relays <span className="muted small">Estimated Times</span></h2>
            <button type="button" className="link small" onClick={() => setOpen(allOpen ? new Set() : new Set(plan.relay_teams.map((t) => t.id)))}>
              {allOpen ? "Close All" : "Open All"}
            </button>
          </div>
          {plan.relay_teams.map((t) => (
            <RelayCard key={t.id} plan={plan} team={t} options={options[`${t.leg_event}|${t.sex}`] ?? []} reload={reload}
              open={open.has(t.id)} onToggle={() => toggle(t.id)} />
          ))}
        </div>
      )}
    </div>
  );
}

// ---- page ----------------------------------------------------------------------

function MeetPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [plan, setPlan] = useState<MeetPlan | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [tab, setTab] = useState<"entries" | "relays">("entries");
  const [editing, setEditing] = useState<MeetForm | null>(null);
  const [limit, setLimit] = useState(""); // the team's event limit, saved with Edit Meet; "" is no limit
  const [openEvents, setOpenEvents] = useState<Set<string>>(new Set());
  const [openRelays, setOpenRelays] = useState<Set<number>>(new Set());
  const [error, setError] = useState("");

  const load = useCallback(() => api<MeetPlan>(`/meets/${id}`).then(setPlan).catch((e) => setError(e.message)), [id]);
  useEffect(() => { load(); api<Meta>("/meta").then(setMeta).catch((e) => setError(e.message)); }, [load]);

  async function save(e: React.FormEvent) {
    e.preventDefault(); if (!editing) return; setError("");
    try {
      await api(`/meets/${id}`, { method: "PUT", json: { ...editing, notes: editing.notes || null } });
      if (plan?.upcoming && limit !== (plan.event_limit ? String(plan.event_limit) : ""))
        await api("/event-limit", { method: "PUT", json: { event_limit: limit ? Number(limit) : null } });
      setEditing(null); load();
    } catch (err) { setError((err as Error).message); }
  }
  async function remove() {
    if (!plan || !window.confirm(`Delete ${plan.name} with its entries and relays? Your predictions stay on the athlete pages.`)) return;
    await api(`/meets/${id}`, { method: "DELETE" });
    router.push("/meets");
  }

  if (!plan || !meta) return error ? <LoadError error={error} /> : <p className="muted">Loading…</p>;
  const relayCount = plan.relay_teams.length;
  const raced = plan.date <= plan.today;
  const addEntries = <AddEntries plan={plan} meta={meta} onAdded={(key) => { setOpenEvents((s) => new Set(s).add(key)); load(); }} />;
  return (
    <div className="stack">
      <PageTop back={<Link href="/meets">← Meets</Link>} title={<>{plan.name}{plan.championship && <span className="badge">Championship</span>}</>}
        sub={
          <>
            {usDate(plan.date)} · {plan.venue === "indoor" ? "Indoor" : "Outdoor"} ·{" "}
            {plan.upcoming
              ? `Predictions as of today${plan.championship ? " (Championship/Tapered where available)" : ""}`
              : `Predicted from races logged before ${usDate(plan.date)}`}
            {plan.notes && <div className="small" style={{ marginTop: 4 }}>{plan.notes}</div>}
          </>
        }>
          <button className="secondary" onClick={() => { setLimit(plan.event_limit ? String(plan.event_limit) : ""); setEditing({ name: plan.name, date: plan.date, venue: plan.venue, championship: plan.championship, notes: plan.notes ?? "" }); }}>Edit Meet</button>
          <button className="secondary" onClick={remove}>Delete</button>
      </PageTop>
      {editing && (
        <form className="panel" onSubmit={save}>
          <h2>Edit Meet</h2>
          <MeetFields f={editing} setF={setEditing} />
          {plan.upcoming && <EventLimit value={limit} onChange={setLimit} />}
          <div className="row" style={{ marginTop: 12 }}>
            <button>Save Changes</button>
            <button type="button" className="secondary" onClick={() => setEditing(null)}>Cancel</button>
          </div>
        </form>
      )}
      {error && <p className="err">{error}</p>}
      <div className="tabs" style={{ margin: 0 }}>
          <button className={tab === "entries" ? "active" : undefined} onClick={() => setTab("entries")}>{raced ? "Results" : "Entries"} ({plan.entries.length})</button>
          <button className={tab === "relays" ? "active" : undefined} onClick={() => setTab("relays")}>Relays ({relayCount})</button>
      </div>
      <OverLimit plan={plan} />
      {tab === "entries" ? (
        <>
          {raced && <MeetSummaryBar plan={plan} onEnter={() => setOpenEvents(new Set(plan.entries.filter((r) => r.result === null).map((r) => groupKey(r.event, r.sex))))} />}
          {plan.upcoming && addEntries}
          <Entries plan={plan} reload={load} open={openEvents} setOpen={setOpenEvents} />
          {!plan.upcoming && addEntries}
        </>
      ) : <Relays plan={plan} reload={load} open={openRelays} setOpen={setOpenRelays} />}
    </div>
  );
}

export default function Page() {
  return <Shell><MeetPage /></Shell>;
}
