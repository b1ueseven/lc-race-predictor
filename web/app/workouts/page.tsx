"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { HowItWorks } from "@/components/HowItWorks";
import { CountsNote } from "@/components/LogForms";
import { PageTop } from "@/components/PageTop";
import Shell, { useMe } from "@/components/Shell";
import { EVENT_GROUPS } from "@/components/EventGroups";
import { api, ApiError, WorkoutRules } from "@/lib/api";
import { sexLabel, shortDate, today } from "@/lib/format";
import { countsToward, guessType, isFlying, MAX_REPS, PastedLine, plausible, readPaste, readPlan, readTime, showTime } from "@/lib/practice";

type Runner = { id: number; first_name: string; last_name: string; name: string; sex: "M" | "F"; grad_year: number | null;
  groups: string[]; active: boolean };
type Practice = { id: string; date: string; workout_type: string; description: string | null; rest_min: number | null;
  timing: string | null; start: string | null; effort: number | null; notes: string | null;
  sets: { athlete_id: number; distance_m: number | null; rep_times: number[] }[] };
type PageData = { athletes: Runner[]; workout_types: string[]; workout_rules: WorkoutRules; recent: Practice[] };

/** The workout being typed. Kept on the device until it's saved, so a locked phone or lost signal loses nothing. */
type Draft = { id: string; editing: boolean; date: string; plan: string; type: string; effort: string; timing: string; rest: string;
  notes: string; picked: number[]; times: Record<number, string[]> };

const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, "0")).join("");
const blank = (): Draft => ({ id: newId(), editing: false, date: today(), plan: "", type: "", effort: "", timing: "Hand", rest: "",
  notes: "", picked: [], times: {} });
const filled = (row?: string[]) => (row ?? []).some((t) => t.trim());
const SHOW_ALL = 40;
const STARTERS = ["3x300", "4x200", "4x150", "3x30 fly", "5x1000"];

function planOf(p: Practice): string {
  if (p.description) return p.description;
  const reps = new Map<number, number>();
  for (const s of p.sets) if (s.distance_m) reps.set(s.distance_m, Math.max(reps.get(s.distance_m) ?? 1, s.rep_times.length));
  return [...reps].map(([d, n]) => `${n}x${d}`).join(" + ");
}

/** A saved practice as a draft: to log the same workout again (names, no times) or to fix it (names and times). */
function draftFrom(p: Practice, fix: boolean): Draft {
  const plan = planOf(p);
  const times: Draft["times"] = {};
  if (fix) {
    const columns = readPlan(plan);
    for (const id of new Set(p.sets.map((s) => s.athlete_id))) {
      const left = new Map<number, string[]>();
      for (const s of p.sets) if (s.athlete_id === id && s.distance_m) left.set(s.distance_m, s.rep_times.map(showTime));
      times[id] = columns.map((d) => left.get(d)?.shift() ?? "");
    }
  }
  return { id: fix ? p.id : newId(), editing: fix, date: fix ? p.date : today(), plan, type: p.workout_type,
    effort: p.effort ? String(p.effort) : "", timing: p.timing ?? "Hand", rest: p.rest_min != null ? String(p.rest_min) : "",
    notes: fix ? p.notes ?? "" : "", picked: [...new Set(p.sets.map((s) => s.athlete_id))], times };
}

function WorkoutsPage() {
  const me = useMe();
  const key = me && !me.demo_today ? `practice-draft-${me.coach_id}` : null;
  const [data, setData] = useState<PageData | null>(null);
  const [f, setF] = useState<Draft>(blank);
  const [choosing, setChoosing] = useState(true); // the list of names is open
  const [group, setGroup] = useState<string | null>(null); // "" is everyone; null is not chosen yet
  const [sex, setSex] = useState("");
  const [search, setSearch] = useState("");
  const [rep, setRep] = useState<number | null>(null); // show one rep at a time, or all
  const [pasting, setPasting] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<{ id: string; text: string } | null>(null);
  const ready = useRef(false);
  const timesPanel = useRef<HTMLElement>(null);

  const load = () => api<PageData>("/practices").then(setData);
  useEffect(() => {
    load().catch((e) => setError(e.message));
    try {
      const kept = key && localStorage.getItem(key);
      if (kept) { const d = { ...blank(), ...JSON.parse(kept) } as Draft; setF(d); setChoosing(!d.picked.length); }
    } catch { /* private browsing, or an unreadable draft: start fresh */ }
    ready.current = true;
  }, [key]);
  useEffect(() => {
    if (!ready.current || !key) return;
    try {
      if (f.plan || f.picked.length || f.notes) localStorage.setItem(key, JSON.stringify(f));
      else localStorage.removeItem(key);
    } catch { /* nothing to keep it in */ }
  }, [f, key]);

  const change = (part: Partial<Draft>) => { setSaved(null); setError(""); setF((d) => ({ ...d, ...part })); };
  const columns = useMemo(() => readPlan(f.plan), [f.plan]);
  const shownRep = rep !== null && rep < columns.length ? rep : null;
  const athletes = useMemo(() => (data?.athletes ?? []).filter((a) => a.active || f.picked.includes(a.id)), [data, f.picked]);
  const ran = athletes.filter((a) => f.picked.includes(a.id));
  const endurance = ran.length > 0 && ran.filter((a) => ["Mid Distance", "Distance"].includes(a.groups[0])).length * 2 > ran.length;
  const guessed = guessType(f.plan, columns, endurance);
  const label = (a: Runner) => (athletes.some((b) => b.id !== a.id && b.name === a.name) && a.grad_year ? `${a.name} '${String(a.grad_year).slice(2)}` : a.name);

  const q = search.trim().toLowerCase();
  const listed = athletes.filter((a) => (!group || a.groups.includes(group)) && (!sex || a.sex === sex) && (!q || a.name.toLowerCase().includes(q)));
  const showNames = athletes.length <= SHOW_ALL || group !== null || !!sex || !!q; // a big roster waits for a group or a name
  const allTicked = listed.length > 0 && listed.every((a) => f.picked.includes(a.id));

  function tick(ids: number[], on: boolean) {
    change({ picked: on ? [...new Set([...f.picked, ...ids])] : f.picked.filter((id) => !ids.includes(id)) });
  }
  function start(d: Draft) {
    if (Object.values(f.times).some(filled) && !window.confirm("Replace the workout you're typing? Its times haven't been saved.")) return;
    setSaved(null); setError(""); setF(d); setChoosing(!d.picked.length); setRep(null); setPasting(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  function setTime(id: number, i: number, text: string) {
    setSaved(null); setError("");
    setF((d) => { const row = [...(d.times[id] ?? [])]; while (row.length < i) row.push(""); row[i] = text; return { ...d, times: { ...d.times, [id]: row } }; });
  }

  // Someone ticked but left blank usually wasn't there, so they're left out, unless nobody has times (a tempo run).
  const cells = (id: number) => columns.map((_, i) => f.times[id]?.[i]?.trim() ?? "");
  const withTimes = ran.filter((a) => cells(a.id).some(Boolean));
  const going = withTimes.length ? withTimes : ran;
  const unread = ran.flatMap((a) => cells(a.id).filter((t, i) => t && readTime(t, columns[i]) === null).map(() => a.name));

  const next = choosing && ran.length > 0 && columns.length > 0 && !withTimes.length; // still ticking names
  function enterTimes() {
    setChoosing(false); setSearch("");
    requestAnimationFrame(() => timesPanel.current?.scrollIntoView({ behavior: "smooth" }));
  }

  async function save() {
    if (!f.plan.trim()) { setError("Type the workout first, like 3x300."); return; }
    if (!ran.length) { setError("Tick who ran."); return; }
    if (unread.length) { setError(`Check the time in red for ${[...new Set(unread)].join(", ")}.`); return; }
    setBusy(true); setError("");
    const distances = [...new Set(columns)];
    try {
      const r = await api<{ id: string; athletes: number }>(`/practices/${f.id}`, {
        method: "PUT",
        json: {
          date: f.date, workout_type: f.type || guessed, description: f.plan.trim(), timing: f.timing || null,
          start: isFlying(f.plan) ? "Flying" : null, effort: f.effort ? Number(f.effort) : null,
          rest_min: f.rest ? Number(f.rest) : null, notes: f.notes.trim() || null,
          athletes: going.map((a) => {
            const sets = distances.map((d) => ({ distance_m: d,
              rep_times: cells(a.id).flatMap((t, i) => (t && columns[i] === d ? [readTime(t, d) as number] : [])) }));
            const run = withTimes.length ? sets.filter((s) => s.rep_times.length) : sets;
            return { athlete_id: a.id, sets: run.length ? run : [{ distance_m: null, rep_times: [] }] };
          }),
        },
      });
      setSaved({ id: r.id, text: `Saved ${f.plan.trim()} for ${r.athletes} ${r.athletes === 1 ? "athlete" : "athletes"}.` });
      setF(blank()); setChoosing(true); setRep(null); setPasting(false); setSearch("");
      window.scrollTo({ top: 0, behavior: "smooth" });
      load().catch(() => {});
    } catch (e) {
      setError(e instanceof ApiError ? e.message
        : key ? "No connection, so this isn't saved yet. Your times are kept on this device. Tap Save again when you're back online."
          : "No connection. Try again in a moment.");
    } finally { setBusy(false); }
  }
  async function remove(id: string, question: string | null) {
    if (question && !window.confirm(question)) return;
    try {
      await api(`/practices/${id}`, { method: "DELETE" });
      setSaved(null);
      if (f.id === id) setF(blank());
      await load();
    } catch (e) { setError((e as Error).message); }
  }

  if (!data) return error ? <LoadError error={error} /> : <p className="muted">Loading…</p>;
  const recent = data.recent;
  return (
    <div className="stack practice">
      <PageTop title={f.editing ? "Fix a Workout" : "Log a Workout"} sub="One workout, everyone who ran it, all their times." />
      {saved && (
        <div className="saved-bar" role="status">
          <span>{saved.text}</span>
          <button type="button" className="link" onClick={() => remove(saved.id, null)}>Undo</button>
        </div>
      )}

      <section className="panel">
        <h2>What They Ran</h2>
        <div className="practice-plan">
          <label className="plan-field">Workout
            <input value={f.plan} onChange={(e) => change({ plan: e.target.value })} placeholder="3x300 or 300, 200, 150" autoComplete="off" maxLength={200} />
          </label>
          <label>Date<input type="date" value={f.date} onChange={(e) => change({ date: e.target.value })} required /></label>
          <label>Effort
            <select value={f.effort} onChange={(e) => change({ effort: e.target.value })}>
              <option value="">Not Set</option>
              {[...new Set([100, 95, 90, 85, 80, 75, 70, ...(f.effort ? [Number(f.effort)] : [])])].sort((a, b) => b - a).map((n) => <option key={n} value={n}>{n}%{n === 100 ? " (All-Out)" : ""}</option>)}
            </select>
          </label>
        </div>
        {!f.plan && (
          <div className="chips" aria-label="Quick picks">
            {recent.length > 0
              ? recent.filter((p, i) => recent.findIndex((o) => planOf(o) === planOf(p)) === i).slice(0, 5).map((p) => (
                <button type="button" key={p.id} className="chip tap" onClick={() => start(draftFrom(p, false))}>
                  {planOf(p)} <span className="muted">· same {new Set(p.sets.map((s) => s.athlete_id)).size}</span>
                </button>))
              : STARTERS.map((s) => <button type="button" key={s} className="chip tap" onClick={() => change({ plan: s })}>{s}</button>)}
          </div>
        )}
        {f.plan.trim() && <CountsNote text={countsToward(data.workout_rules, { type: f.type || guessed, distances: columns, flying: isFlying(f.plan),
          effort: f.effort ? Number(f.effort) : null, date: f.date }, today())} />}
        <details className="practice-more">
          <summary>{f.type || (f.plan ? guessed : "Type")} · {f.timing}{f.rest ? ` · ${f.rest} min rest` : ""} · <span className="link-like">Change</span></summary>
          <div className="form">
            <label className="wide">Workout Type
              <select value={f.type} onChange={(e) => change({ type: e.target.value })}>
                <option value="">Automatic{f.plan ? ` (${guessed})` : ""}</option>
                {[...data.workout_types, ...(f.type && !data.workout_types.includes(f.type) ? [f.type] : [])].map((t) => <option key={t}>{t}</option>)}
              </select>
            </label>
            <label>Timing
              <select value={f.timing} onChange={(e) => change({ timing: e.target.value })}><option>Hand</option><option>FAT</option><option>GPS Watch</option></select>
            </label>
            <label>Rest (min)<input inputMode="decimal" value={f.rest} onChange={(e) => change({ rest: e.target.value.replace(/[^\d.]/g, "") })} /></label>
            <label className="wide">Notes<input value={f.notes} onChange={(e) => change({ notes: e.target.value })} placeholder="Windy, on grass…" /></label>
          </div>
        </details>
      </section>

      <section className="panel">
        <div className="row between">
          <h2 style={{ margin: 0 }}>Who Ran{ran.length > 0 && <span className="muted small"> {ran.length} ticked</span>}</h2>
          {!choosing && <button type="button" className="secondary" onClick={() => setChoosing(true)}>Add or Remove</button>}
        </div>
        {choosing && (athletes.length === 0 ? <p className="muted">Add athletes on the Roster page first.</p> : <>
          <div className="chips">
            {["", ...EVENT_GROUPS].map((g) => (
              <button type="button" key={g} className={`chip tap ${group === g ? "on" : ""}`} aria-pressed={group === g} onClick={() => setGroup(group === g ? null : g)}>{g || "Everyone"}</button>
            ))}
            {(["M", "F"] as const).map((s) => (
              <button type="button" key={s} className={`chip tap ${sex === s ? "on" : ""}`} aria-pressed={sex === s} onClick={() => setSex(sex === s ? "" : s)}>{sexLabel(s)}</button>
            ))}
          </div>
          <div className="row" style={{ margin: "12px 0" }}>
            <input className="who-search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Find a name" aria-label="Find a name" autoComplete="off"
              onKeyDown={(e) => { if (e.key === "Enter" && q && listed.length) { e.preventDefault(); tick([listed[0].id], !f.picked.includes(listed[0].id)); setSearch(""); } }} />
            <button type="button" className="secondary" disabled={!listed.length || !showNames} onClick={() => tick(listed.map((a) => a.id), !allTicked)}>
              {!showNames ? "Tick All" : allTicked ? `Untick ${listed.length}` : `Tick All ${listed.length}`}
            </button>
          </div>
          {!showNames && <p className="muted small" style={{ margin: 0 }}>Pick a group or type a name.</p>}
          {showNames && <div className="who">
            {listed.map((a) => {
              const on = f.picked.includes(a.id);
              return <button type="button" key={a.id} className={`who-name ${on ? "on" : ""}`} aria-pressed={on} onClick={() => tick([a.id], !on)}>{label(a)}</button>;
            })}
            {!listed.length && <p className="muted">No one matches.</p>}
          </div>}
        </>)}
        {!choosing && <p className="small muted" style={{ margin: "8px 0 0" }}>{ran.map(label).join(", ") || "No one ticked yet."}</p>}
      </section>

      <section className="panel times-panel" ref={timesPanel}>
        <div className="row between">
          <h2 style={{ margin: 0 }}>Times</h2>
          <button type="button" className="secondary" aria-expanded={pasting} onClick={() => setPasting(!pasting)}>{pasting ? "Close" : "Paste a List"}</button>
        </div>
        {pasting && <Paste athletes={athletes} picked={f.picked} columns={columns} plan={f.plan} label={label}
          onUse={(plan, rows) => {
            const times = { ...f.times };
            for (const [id, row] of rows) times[id] = row;
            change({ plan, times, picked: [...new Set([...f.picked, ...rows.map(([id]) => id)])] });
            setPasting(false); setChoosing(false); setRep(null);
          }} />}
        {!pasting && (columns.length === 0
          ? <p className="muted small" style={{ marginBottom: 0 }}>{f.plan ? "No rep distance in this workout, so it saves who ran it without times. To add times, type it like 3x300." : "Type the workout above, like 3x300, and a box for each rep shows up here."}</p>
          : ran.length === 0 ? <p className="muted small" style={{ marginBottom: 0 }}>Tick who ran, or paste a list of names and times.</p>
            : <>
              {columns.length > 1 && (
                <div className="tabs" style={{ margin: "12px 0 0" }}>
                  <button type="button" className={shownRep === null ? "active" : ""} onClick={() => setRep(null)}>All Reps</button>
                  {columns.map((_, i) => <button type="button" key={i} className={shownRep === i ? "active" : ""} onClick={() => setRep(i)}>Rep {i + 1}</button>)}
                </div>
              )}
              <p className="muted small" style={{ margin: "10px 0 4px" }}>No need for the decimal point or colon: {columns[0] >= 600 ? "235 is 2:35" : "382 is 38.2"}. Enter moves down.</p>
              <div className="times">
                {ran.map((a) => (
                  <div className="times-row" key={a.id}>
                    <span className="times-name">{label(a)}</span>
                    <span className="times-cells">
                      {columns.map((d, i) => (shownRep === null || shownRep === i) && (
                        <TimeCell key={i} name={`${a.name}, rep ${i + 1}, ${d} meters`} hint={String(d)} distance={d} column={i}
                          value={f.times[a.id]?.[i] ?? ""} onChange={(t) => setTime(a.id, i, t)} />
                      ))}
                    </span>
                  </div>
                ))}
              </div>
            </>)}
      </section>

      {(f.plan || f.picked.length > 0 || error) && <div className="save-bar">
        {next
          ? <button type="button" onClick={enterTimes}>Next: Enter Times</button>
          : <button type="button" disabled={busy || !ran.length || !f.plan.trim()} onClick={save}>
            {busy ? "Saving…" : ran.length ? `Save ${going.length} ${going.length === 1 ? "Athlete" : "Athletes"}${columns.length && !withTimes.length ? " Without Times" : ""}` : "Save Workout"}
          </button>}
        {(f.plan || f.picked.length > 0) && <button type="button" className="ghost" disabled={busy} onClick={() => start(blank())}>{f.editing ? "Cancel" : "Clear"}</button>}
        <span className="small" role="status">
          {error ? <span className="err">{error}</span>
            : withTimes.length > 0 && withTimes.length < ran.length ? <span className="muted">{ran.length - withTimes.length} ticked with no times won&apos;t be saved</span> : null}
        </span>
      </div>}

      {recent.length > 0 && (
        <section className="panel">
          <h2>Recent Workouts</h2>
          <ul className="cards">
            {recent.map((p) => {
              const n = new Set(p.sets.map((s) => s.athlete_id)).size;
              return (
                <li key={p.id} className="practice-past">
                  <span><b>{planOf(p)}</b><span className="small muted"> · {shortDate(p.date)} · {n} {n === 1 ? "athlete" : "athletes"} · {p.workout_type}</span></span>
                  <span className="row" style={{ gap: 16 }}>
                    <button type="button" className="link" onClick={() => start(draftFrom(p, false))}>Log Again</button>
                    <button type="button" className="link" onClick={() => start(draftFrom(p, true))}>Fix Times</button>
                    <button type="button" className="link" onClick={() => remove(p.id, `Delete ${planOf(p)} from ${shortDate(p.date)} for all ${n}? This can't be undone.`)}>Delete</button>
                  </span>
                </li>
              );
            })}
          </ul>
        </section>
      )}
      <HowItWorks>
        <p>Flying 30s and 120, 150, 200 and 300 reps from the past 6 weeks nudge sprint predictions a little. Everything else is saved with the athlete but doesn&apos;t change a prediction yet.</p>
        <p>The workout type fills in from the distance. Change it if it&apos;s wrong, because it decides whether the reps count.</p>
      </HowItWorks>
    </div>
  );
}

function TimeCell({ name, hint, distance, column, value, onChange }: {
  name: string; hint: string; distance: number; column: number; value: string; onChange: (t: string) => void;
}) {
  const time = readTime(value, distance);
  const bad = value.trim() !== "" && time === null;
  const odd = time !== null && !plausible(time, distance);
  return (
    <input className={`time-cell ${bad ? "bad" : odd ? "odd" : ""}`} data-column={column} inputMode="decimal" autoComplete="off" enterKeyHint="next"
      aria-label={name} aria-invalid={bad} title={odd ? "This looks off for the distance" : undefined} placeholder={hint}
      value={value} onChange={(e) => onChange(e.target.value)}
      onBlur={() => { if (time !== null) onChange(showTime(time)); }}
      onKeyDown={(e) => {
        if (e.key !== "Enter" && e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
        e.preventDefault();
        const same = [...document.querySelectorAll<HTMLInputElement>(`.time-cell[data-column="${column}"]`)];
        const next = same[same.indexOf(e.currentTarget) + (e.key === "ArrowUp" ? -1 : 1)]
          ?? (e.key === "Enter" ? document.querySelector<HTMLInputElement>(`.time-cell[data-column="${column + 1}"]`) : null);
        if (next) { next.focus(); next.select(); } else if (e.key === "Enter") e.currentTarget.blur();
      }} />
  );
}

/** Paste names and times from notes, a text or a spreadsheet, check who's who, then fill in the boxes. */
function Paste({ athletes, picked, columns, plan, label, onUse }: {
  athletes: Runner[]; picked: number[]; columns: number[]; plan: string; label: (a: Runner) => string;
  onUse: (plan: string, rows: [number, string[]][]) => void;
}) {
  const [text, setText] = useState("");
  const [chosen, setChosen] = useState<Record<number, string>>({}); // line number -> athlete id, or "skip"
  const read = useMemo(() => readPaste(text, athletes, picked), [text, athletes, picked]);
  const most = Math.max(0, ...read.lines.map((l) => l.times.length));

  // A workout written in the list is used when none is typed. Extra reps are added when every rep is the same distance.
  let thePlan = plan.trim() ? plan : read.plan ?? "";
  let cols = plan.trim() ? columns : readPlan(thePlan);
  if (cols.length && most > cols.length && most <= MAX_REPS && cols.every((d) => d === cols[0])) {
    thePlan = `${most}x${cols[0]}${isFlying(thePlan) ? " fly" : ""}`; cols = Array(most).fill(cols[0]);
  }
  const whose = (l: PastedLine, i: number) => (chosen[i] === "skip" ? null : chosen[i] ? Number(chosen[i]) : l.ids.length === 1 ? l.ids[0] : undefined);
  const used = read.lines.map(whose);
  const twice = used.some((id, i) => id && used.indexOf(id) !== i);
  const asking = used.filter((id) => id === undefined).length;
  const tooMany = cols.length > 0 && most > cols.length;
  const problem = !cols.length ? "Type the workout above first, like 3x300, or put it on the first line."
    : tooMany ? `One line has ${most} times, but the workout has ${cols.length} ${cols.length === 1 ? "rep" : "reps"}.`
      : asking ? `Choose who ${asking === 1 ? "1 line is" : `${asking} lines are`} for.`
        : twice ? "Two lines are for the same athlete." : "";
  const rows = read.lines.flatMap((l, i): [number, string[]][] => (used[i] ? [[used[i] as number, l.times.map((t, j) => {
    const s = cols[j] ? readTime(t, cols[j]) : null;
    return s === null ? t : showTime(s);
  })]] : []));

  return (
    <div style={{ marginTop: 12 }}>
      <label>One athlete per line, with their times
        <textarea rows={6} value={text} onChange={(e) => { setText(e.target.value); setChosen({}); }} placeholder={"Smith 38.2 38.9 39.5\nJane Lee: 41.0, 41.6, 42.2"} />
      </label>
      {read.lines.length > 0 && <>
        <div className="paste-lines">
          {read.lines.map((l, i) => (
            <div key={i} className="paste-line">
              <select aria-label={`Athlete for ${l.line}`} className={used[i] === undefined ? "ask" : ""} value={chosen[i] ?? (l.ids.length === 1 ? String(l.ids[0]) : "")}
                onChange={(e) => setChosen({ ...chosen, [i]: e.target.value })}>
                <option value="">Choose…</option>
                {l.ids.length > 1 && <optgroup label="Could be">{l.ids.map((id) => athletes.find((a) => a.id === id)).map((a) => a && <option key={a.id} value={a.id}>{label(a)}</option>)}</optgroup>}
                <optgroup label={l.ids.length > 1 ? "Everyone Else" : "Everyone"}>{athletes.filter((a) => l.ids.length < 2 || !l.ids.includes(a.id)).map((a) => <option key={a.id} value={a.id}>{label(a)}</option>)}</optgroup>
                <option value="skip">Skip This Line</option>
              </select>
              <span className="small muted">{l.line}</span>
            </div>
          ))}
        </div>
        <div className="row" style={{ marginTop: 12 }}>
          <button type="button" disabled={!!problem || !rows.length} onClick={() => onUse(thePlan, rows)}>Fill In {rows.length} {rows.length === 1 ? "Athlete" : "Athletes"}</button>
          {problem && <span className="small err">{problem}</span>}
        </div>
      </>}
    </div>
  );
}

export default function Page() {
  return <Shell><WorkoutsPage /></Shell>;
}
