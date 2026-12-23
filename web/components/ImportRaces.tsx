"use client";

import { useState } from "react";
import { api, ImportPreview, Predictions } from "@/lib/api";
import { eventName, fmtTime, shortDate } from "@/lib/format";

const STATUS: Record<string, string> = { new: "New", already: "Already Logged", adds_date: "Adds Real Date" };

// Paste (or load a .txt/.csv of) one athlete's race history, check it, then import it.
export function ImportRaces({ athleteId, name, onSaved }: { athleteId: number; name: string; onSaved: (p: Predictions) => void }) {
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [skip, setSkip] = useState<Set<number>>(new Set());
  const [done, setDone] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function reset() { setPreview(null); setDone(""); setError(""); setSkip(new Set()); }

  async function loadFile(f: File | undefined) {
    if (!f) return;
    if (f.size > 1_000_000) { setError("That file is too big. Use a .txt or .csv of one athlete's races."); return; }
    setText(await f.text());
    reset();
  }

  async function check() {
    setBusy(true); reset();
    try { setPreview(await api<ImportPreview>(`/athletes/${athleteId}/import/preview`, { method: "POST", json: { text } })); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  async function commit() {
    setBusy(true); setError("");
    try {
      const r = await api<{ created: number; dates_added: number; already_entered: number; predictions: Predictions }>(
        `/athletes/${athleteId}/import/commit`, { method: "POST", json: { text, skip_lines: Array.from(skip) } });
      setDone(`Imported ${r.created} race${r.created === 1 ? "" : "s"}` +
        (r.dates_added ? `, added real dates to ${r.dates_added}` : "") +
        (r.already_entered ? `, ${r.already_entered} already logged` : "") + ". Predictions updated.");
      setPreview(null); setText("");
      onSaved(r.predictions);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  const toImport = preview ? preview.races.filter((r) => r.status !== "already" && !skip.has(r.line)).length : 0;

  return (
    <div className="stack" style={{ gap: 10 }}>
      <p className="small muted" style={{ margin: 0 }}>
        Paste {name}&apos;s results from anywhere: their whole Athletic.net profile (select the page and copy; every
        season on it is read, and PB/SB markers are fine), a MileSplit page, a results sheet, or your own notes. Season headings such as <b>2025 Outdoor</b> and event headings such
        as <b>400 Meters</b> are understood, and lines like <b>4/12/2025, 400m, 52.31, League Meet</b> work too. Races
        with no date get one spread through their season. Races already logged aren&apos;t added twice.
      </p>
      <textarea rows={8} value={text} onChange={(e) => { setText(e.target.value); reset(); }}
        placeholder={"2025 Outdoor\n400 Meters\n52.31  Apr 12  League Meet\n53.04  Mar 29  Season Opener"} />
      <div className="row">
        <button type="button" onClick={check} disabled={!text.trim() || busy}>Check Races</button>
        <label className="small" style={{ flexDirection: "row", alignItems: "center", gap: 8, minWidth: 0, maxWidth: "100%" }}><span className="nowrap">or load a file</span>
          <input type="file" style={{ minWidth: 0 }} accept=".txt,.csv,.tsv,text/plain,text/csv" onChange={(e) => loadFile(e.target.files?.[0])} />
        </label>
      </div>
      {error && <div className="err">{error}</div>}
      {done && <div className="ok">{done}</div>}
      {preview && (
        <>
          <div className="small">
            Found <b>{preview.races.length}</b> races: {preview.new} new
            {preview.adds_date ? `, ${preview.adds_date} already logged with an estimated date (the real date will be added)` : ""}
            {preview.already ? `, ${preview.already} already logged` : ""}. Untick any you don&apos;t want.
          </div>
          {preview.warnings.length > 0 && (
            <ul className="small muted" style={{ margin: 0 }}>{preview.warnings.slice(0, 8).map((w) => <li key={w}>{w}</li>)}</ul>
          )}
          {preview.races.length > 0 && (
            <div className="table-scroll"><table className="import-preview">
              <thead><tr><th></th><th>Date</th><th>Event</th><th className="num">Time</th><th className="hide-mobile">Meet and Season</th><th></th></tr></thead>
              <tbody>
                {preview.races.map((r) => {
                  const already = r.status === "already";
                  const off = already || skip.has(r.line);
                  return (
                    <tr key={r.line} className={off ? "dim" : undefined} title={`Line ${r.line}: ${r.text}`}>
                      <td><input type="checkbox" disabled={already} checked={!off} aria-label="Import this race"
                        onChange={() => { const s = new Set(skip); if (s.has(r.line)) s.delete(r.line); else s.add(r.line); setSkip(s); }} /></td>
                      <td className="nowrap">{shortDate(r.date)}{r.estimated && <span className="muted small" title="No date given: estimated from race order"> est.</span>}</td>
                      <td className="nowrap">{eventName(r.venue === "xc" ? `xc:${r.event}` : r.event)}{r.relay && " Split"}{r.venue === "indoor" && " (Indoor)"}</td>
                      <td className="num nowrap">{fmtTime(r.mark)}{r.hand_timed && " h"}</td>
                      <td className="small hide-mobile meet-cell">{r.meet}<div className="muted">{r.season}</div></td>
                      <td className="num"><span className={`badge${r.status === "new" ? "" : " grey"}`}>{STATUS[r.status]}</span></td>
                    </tr>
                  );
                })}
              </tbody>
            </table></div>
          )}
          <div className="row">
            <button type="button" onClick={commit} disabled={busy || toImport === 0}>Import {toImport} {toImport === 1 ? "Race" : "Races"}</button>
          </div>
        </>
      )}
    </div>
  );
}
