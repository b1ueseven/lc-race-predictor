"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { PageTop } from "@/components/PageTop";
import Shell from "@/components/Shell";
import { api, EstimatedDates, EstimatedRace } from "@/lib/api";
import { eventName, fmtTime, sexLabel, shortDate, today, usDate } from "@/lib/format";

const OTHER = "other";
const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
const eventKey = (r: EstimatedRace) => (r.venue === "xc" ? `xc:${r.event}` : r.event);
/** Track events by distance, hurdles after the flat races. */
const order = (code: string) => (/H$|SC$/.test(code) ? 1e6 : 0) + (parseFloat(code.replace("xc:", "").replace("2mile", "3219m").replace(/^mile/, "1609m")) || 0);

function FixDates() {
  const [data, setData] = useState<EstimatedDates | null>(null);
  const [sex, setSex] = useState("");
  const [event, setEvent] = useState("");
  const [find, setFind] = useState("");
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [meet, setMeet] = useState("");
  const [other, setOther] = useState({ date: "", name: "" });
  const [done, setDone] = useState("");
  const [error, setError] = useState("");
  const [failed, setFailed] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback((season: number | null = null) =>
    api<EstimatedDates>(`/imports/dates${season ? `?season_id=${season}` : ""}`).then(setData), []);
  useEffect(() => { load().catch((e) => setFailed((e as Error).message)); }, [load]);

  function pickSeason(id: number) {
    setPicked(new Set()); setMeet(""); setEvent(""); setDone("");
    load(id).catch((e) => setError((e as Error).message));
  }

  const events = useMemo(() => Array.from(new Set((data?.races ?? []).map(eventKey))).sort((a, b) => order(a) - order(b)), [data]);
  const chosen = meet === OTHER || meet === "" ? null : data?.meets[Number(meet)] ?? null;
  const day = chosen?.date ?? (meet === OTHER ? other.date : "");
  const shown = useMemo(() => {
    const words = find.trim().toLowerCase();
    const rows = (data?.races ?? []).filter((r) => (!sex || r.sex === sex) && (!event || eventKey(r) === event) && (!words || r.name.toLowerCase().includes(words)));
    if (!day) return rows;
    const away = (r: EstimatedRace) => Math.abs(Date.parse(r.date) - Date.parse(day));
    return [...rows].sort((a, b) => away(a) - away(b));  // the likeliest races for this meet first
  }, [data, sex, event, find, day]);

  if (failed) return <LoadError error={failed} />;
  if (!data) return <div className="muted">Loading…</div>;

  const allShown = shown.length > 0 && shown.every((r) => picked.has(r.id));
  const toggle = (id: number) => setPicked((old) => { const s = new Set(old); if (s.has(id)) s.delete(id); else s.add(id); return s; });
  const toggleAll = () => setPicked((old) => { const s = new Set(old); shown.forEach((r) => { if (allShown) s.delete(r.id); else s.add(r.id); }); return s; });

  async function save() {
    setBusy(true); setError(""); setDone("");
    try {
      const r = await api<{ fixed: number }>("/imports/dates", { method: "POST",
        json: { mark_ids: Array.from(picked), date: day, meet: chosen?.name ?? (other.name || null) } });
      setDone(`${plural(r.fixed, "race")} set to ${usDate(day)}${chosen ? `, ${chosen.name}` : ""}. Predictions updated.`);
      setPicked(new Set());
      await load(data?.season_id ?? null);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  return (
    <div className="stack">
      <PageTop back={<Link href="/import">← Import</Link>} title="Fix Dates"
        sub={data.total ? `${plural(data.total, "race has an estimated date", "races have estimated dates")}.` : "Every race has its real date."} />

      {done && <p className="ok" role="status" style={{ margin: 0 }}>{done}</p>}

      {data.total > 0 && <>
        <section className="panel">
          <h2>What This Changes</h2>
          <p style={{ margin: "6px 0 0" }}>
            Predictions hardly move, because times and race order are already right. Real dates matter for new PRs, who hasn&apos;t raced lately, workouts
            before a race, and the Track Record page.
          </p>
          <p style={{ margin: "10px 0 0" }}>
            <b>Fastest way:</b> <Link href="/import?from=meet">paste a meet&apos;s results</Link>. Everyone who ran there gets the real date at once.
          </p>
        </section>

        <section className="panel stack" style={{ gap: 14 }}>
          <div>
            <h2 style={{ margin: 0 }}>Pick Races Yourself</h2>
            <p className="muted small" style={{ margin: "4px 0 0" }}>Choose a meet, tick the races run there, and save. The closest races come first.</p>
          </div>
          <div className="form">
            <label className="wide">Season
              <select value={data.season_id ?? ""} onChange={(e) => pickSeason(Number(e.target.value))}>
                {data.seasons.map((s) => <option key={s.id} value={s.id}>{s.label} ({s.races})</option>)}
              </select>
            </label>
            <label className="wide">Meet
              <select value={meet} onChange={(e) => setMeet(e.target.value)}>
                <option value="">Choose…</option>
                {data.meets.map((m, i) => <option key={`${m.date}${m.name}`} value={i}>{shortDate(m.date)} · {m.name}</option>)}
                <option value={OTHER}>Another Date</option>
              </select>
            </label>
            {meet === OTHER && <>
              <label>Date<input type="date" max={today()} value={other.date} onChange={(e) => setOther({ ...other, date: e.target.value })} /></label>
              <label>Meet Name (Optional)<input value={other.name} maxLength={200} onChange={(e) => setOther({ ...other, name: e.target.value })} /></label>
            </>}
          </div>
          <div className="form">
            <label>Team
              <select value={sex} onChange={(e) => setSex(e.target.value)}><option value="">Boys and Girls</option><option value="M">Boys</option><option value="F">Girls</option></select>
            </label>
            <label>Event
              <select value={event} onChange={(e) => setEvent(e.target.value)}>
                <option value="">All Events</option>
                {events.map((x) => <option key={x} value={x}>{eventName(x)}</option>)}
              </select>
            </label>
            <label className="wide">Athlete<input value={find} placeholder="Find by Name" onChange={(e) => setFind(e.target.value)} /></label>
          </div>
          <div className="fix-bar">
            <button disabled={busy || !picked.size || !day} onClick={save}>{busy ? "Saving…" : picked.size ? `Save ${plural(picked.size, "Date")}` : "Save Dates"}</button>
            <span className="muted small">{!day ? "Choose a meet first." : picked.size ? `${plural(picked.size, "race")} to ${usDate(day)}` : "Tick the races run at this meet."}</span>
            {picked.size > 0 && <button type="button" className="link small" onClick={() => setPicked(new Set())}>Clear</button>}
          </div>
          {error && <div className="err" role="alert">{error}</div>}
          <div className="table-scroll"><table className="fix-table">
            <thead><tr>
              <th><input type="checkbox" checked={allShown} disabled={!shown.length} onChange={toggleAll} aria-label="Tick every race shown" /></th>
              <th>Athlete</th><th>Event</th><th className="num">Time</th><th className="num">Est. Date</th>
            </tr></thead>
            <tbody>{shown.map((r) => (
              <tr key={r.id} onClick={(e) => { if (!(e.target instanceof HTMLInputElement)) toggle(r.id); }}>
                <td><input type="checkbox" checked={picked.has(r.id)} onChange={() => toggle(r.id)} aria-label={`${r.name}, ${eventName(eventKey(r))}, ${fmtTime(r.mark)}`} /></td>
                <td><b>{r.name}</b>{!sex && <span className="muted small hide-mobile"> · {sexLabel(r.sex)}</span>}</td>
                <td>{eventName(eventKey(r))}{r.kind === "relay_split" && " Split"}</td>
                <td className="num nowrap">{fmtTime(r.mark)}{r.hand_timed && " h"}</td>
                <td className="num nowrap muted">{shortDate(r.date)}</td>
              </tr>
            ))}</tbody>
          </table></div>
          {shown.length === 0 && <p className="muted" style={{ margin: 0 }}>No races match.</p>}
        </section>
      </>}
      {data.total === 0 && <p style={{ margin: 0 }}><Link href="/import">Back to Import</Link></p>}
    </div>
  );
}

export default function Page() {
  return <Shell><FixDates /></Shell>;
}
