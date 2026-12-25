"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { FixDatesLink } from "@/components/FixDatesLink";
import { api, MeetResultRow, MeetResultsPreview, MeetSummary } from "@/lib/api";
import { eventName, fmtTime, sexLabel, shortDate, today, usDate, venueForDate } from "@/lib/format";

const STATUS = { new: "New", adds_date: "Adds Real Date", already: "Already Logged" };
const OTHER = "other";
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const keyOf = (r: MeetResultRow) => `${r.athlete_id}|${r.event}|${r.mark}`;
type Done = { created: number; dates_added: number; already_entered: number };

/** One meet's results, copied from anywhere they're posted. Only the coach's own athletes are kept. */
export default function ImportMeet({ onSaved }: { onSaved?: () => void }) {
  const [meets, setMeets] = useState<MeetSummary[] | null>(null);
  const [pick, setPick] = useState(OTHER);
  const [other, setOther] = useState({ name: "", date: "", venue: "outdoor" });
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<MeetResultsPreview | null>(null);
  const [skip, setSkip] = useState<Set<string>>(new Set());
  const [done, setDone] = useState<{ meet: string; r: Done } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const asked = useRef(0);

  useEffect(() => {
    api<{ today: string; meets: MeetSummary[] }>("/meets").then((d) => {
      const past = d.meets.filter((m) => m.date <= d.today).slice(0, 40);  // newest first
      setMeets(past);
      if (past.length) setPick(String(past[0].id));
    }).catch((e) => { setMeets([]); setError((e as Error).message); });
  }, []);

  const known = meets?.find((m) => String(m.id) === pick);
  const meet = known ? { name: known.name, date: known.date, venue: known.venue as string } : other;

  // Read the paste as soon as there's a meet and some results.
  useEffect(() => {
    const mine = ++asked.current;
    setPreview(null); setSkip(new Set());
    if (!text.trim() || !meet.date) return;
    setError("");
    const wait = setTimeout(async () => {
      setBusy(true);
      try {
        const p = await api<MeetResultsPreview>("/imports/meet/preview", { method: "POST", json: { text, date: meet.date, venue: meet.venue } });
        if (mine === asked.current) setPreview(p);
      } catch (e) { if (mine === asked.current) setError((e as Error).message); } finally { if (mine === asked.current) setBusy(false); }
    }, 350);
    return () => clearTimeout(wait);
  }, [text, meet.date, meet.venue]);

  async function save() {
    setBusy(true); setError("");
    try {
      const skipped = (preview?.races ?? []).filter((r) => skip.has(keyOf(r))).map((r) => [r.athlete_id, r.event, r.mark]);
      const r = await api<Done>("/imports/meet/commit", { method: "POST", json: { text, date: meet.date, meet: meet.name || null, venue: meet.venue, skip: skipped } });
      setDone({ meet: meet.name || usDate(meet.date), r });
      setText(""); setVersion((v) => v + 1); onSaved?.();
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  const saving = preview?.races.filter((r) => r.status !== "already" && !skip.has(keyOf(r))).length ?? 0;

  return (
    <div className="stack">
      <div className="panel stack" style={{ gap: 12 }}>
        <div>
          <h2 style={{ margin: 0 }}>One Meet&apos;s Results</h2>
          <p className="muted small" style={{ margin: "4px 0 0" }}>Pick the meet, then copy its whole results page and paste it. Every race gets the meet&apos;s real date.</p>
        </div>
        <div className="row level">
          <label style={{ minWidth: 0, maxWidth: "100%" }}>Meet
            <select style={{ maxWidth: "100%" }} value={pick} onChange={(e) => { setPick(e.target.value); setDone(null); }}>
              {(meets ?? []).map((m) => <option key={m.id} value={m.id}>{shortDate(m.date)} · {m.name}</option>)}
              <option value={OTHER}>Another Meet</option>
            </select>
          </label>
          {pick === OTHER && <>
            <label>Date<input type="date" max={today()} value={other.date}
              onChange={(e) => setOther({ ...other, date: e.target.value, venue: e.target.value ? venueForDate(e.target.value) : other.venue })} /></label>
            <label>Meet Name (Optional)<input value={other.name} maxLength={200} onChange={(e) => setOther({ ...other, name: e.target.value })} /></label>
            <label>Season
              <select value={other.venue} onChange={(e) => setOther({ ...other, venue: e.target.value })}>
                <option value="outdoor">Outdoor</option><option value="indoor">Indoor</option><option value="xc">Cross Country</option>
              </select>
            </label>
          </>}
        </div>
        <label>Results
          <textarea rows={8} value={text} onChange={(e) => { setText(e.target.value); setDone(null); }} style={{ width: "100%", fontFamily: "monospace" }}
            placeholder={"100 Meters Varsity - Finals\n1.  12  Athlete Name  11.40  School\n..."} />
        </label>
        {text.trim() && !meet.date && <p className="small" style={{ margin: 0 }}>Choose the meet&apos;s date to go on.</p>}
        {busy && <p className="muted small" style={{ margin: 0 }}>Reading…</p>}
        {error && <div className="err" role="alert">{error}</div>}
        <details className="small">
          <summary>Where to Find Results</summary>
          <ul style={{ margin: "6px 0 0", paddingLeft: 20, lineHeight: 1.6 }}>
            <li>On Athletic.net, open the meet from your team&apos;s calendar and click its results. This doesn&apos;t need a paid plan.</li>
            <li>A timing company&apos;s results page works too, as does a results file you can select text in.</li>
            <li>Select everything (Ctrl+A or Cmd+A) and copy. Only athletes on your roster are kept.</li>
            <li>Field events and relay teams are skipped.</li>
          </ul>
        </details>
      </div>

      {preview && (
        <div className="panel stack" style={{ gap: 12 }}>
          <h2 style={{ margin: 0 }}>{plural(preview.races.length, "Race")} Found</h2>
          {preview.races.length > 0 && (
            <p style={{ margin: 0 }}>
              {[preview.new && `${preview.new} new`, preview.adds_date && `${preview.adds_date} already saved, now with a real date`,
                preview.already && `${preview.already} already logged`].filter(Boolean).join(", ")}. Untick any that aren&apos;t your athlete.
            </p>
          )}
          {preview.warnings.map((w) => <div key={w} className="warnbox">{w}</div>)}
          {preview.races.length > 0 && (
            <div className="table-scroll"><table className="import-preview">
              <thead><tr><th></th><th>Athlete</th><th>Event</th><th className="num">Time</th><th></th></tr></thead>
              <tbody>{preview.races.map((r) => {
                const k = keyOf(r), already = r.status === "already", off = already || skip.has(k);
                return (
                  <tr key={`${k}|${r.round}`} className={off ? "dim" : undefined}>
                    <td><input type="checkbox" disabled={already} checked={!off} aria-label={`Import ${r.name}, ${eventName(r.event)}`}
                      onChange={() => { const s = new Set(skip); if (s.has(k)) s.delete(k); else s.add(k); setSkip(s); }} /></td>
                    <td><b>{r.name}</b><span className="muted small hide-mobile"> · {sexLabel(r.sex)}</span></td>
                    <td>{eventName(meet.venue === "xc" ? `xc:${r.event}` : r.event)}{r.relay && " Split"}{r.round && <span className="muted small"> · {r.round}</span>}</td>
                    <td className="num nowrap">{fmtTime(r.mark)}{r.hand_timed && " h"}</td>
                    <td className="num"><span className={`badge${r.status === "new" ? "" : " grey"}`}>{STATUS[r.status]}</span></td>
                  </tr>
                );
              })}</tbody>
            </table></div>
          )}
          {saving > 0 && <div className="row"><button disabled={busy} onClick={save}>Import {plural(saving, "Race")}</button></div>}
        </div>
      )}

      {done && (
        <div className="panel">
          <h2>Import Finished: {done.meet}</h2>
          <p className="ok" style={{ margin: 0 }}>
            {[done.r.created && `${plural(done.r.created, "race")} added`, done.r.dates_added && `${plural(done.r.dates_added, "race")} given a real date`,
              done.r.already_entered && `${done.r.already_entered} already logged`].filter(Boolean).join(", ") || "Nothing needed changing"}.
          </p>
          <FixDatesLink version={version} />
          <p style={{ margin: "8px 0 0" }}><Link href="/roster">Go to Roster</Link></p>
        </div>
      )}
    </div>
  );
}
