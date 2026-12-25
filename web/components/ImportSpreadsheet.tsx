"use client";

import Link from "next/link";
import { useState } from "react";
import { FixDatesLink } from "@/components/FixDatesLink";
import { api } from "@/lib/api";
import { looksLikeSeasonPage } from "@/lib/athletic";

type Preview = {
  sheets: string[]; sheet: string | null; headers: string[]; row_count: number;
  sample: (string | null)[][]; fields: string[]; suggested: Record<string, number | null>;
};
type Result = { created: number; updated: number; skipped: number; error_count: number; dry_run: boolean;
  errors: { row: number; message: string }[]; athletes_added?: number; new_athletes?: string[] };

const KINDS: Record<string, { label: string; help: string; template: string[][] }> = {
  results: { label: "Race Results", help: "One row per race. New athletes are added to your roster, so this is the only sheet you need to start. Races already saved aren't added twice, and a real date replaces an estimated one.",
    template: [["Name", "Boys/Girls", "Grad Year", "Date", "Meet", "Event", "Time"],
      ["Example Athlete", "Girls", "2028", "4/17/2027", "League Meet", "800m", "2:31.20"],
      ["Example Athlete", "Girls", "2028", "4/17/2027", "League Meet", "400m", "64.18"]] },
  roster: { label: "Roster", help: "One row per athlete: name, Boys/Girls, grad year and event group. Importing again updates athletes instead of doubling them.",
    template: [["Name", "Boys/Girls", "Grad Year", "Event Group"], ["Example Athlete", "Girls", "2028", "Mid Distance"]] },
  workouts: { label: "Workout Log", help: "The Log tab of the 2027 workout log sheet, or the same columns. Example rows are skipped.", template: [] },
  mileage: { label: "Weekly Mileage", help: "The Mileage tab of the workout log sheet.", template: [] },
};
/** The fields a sheet must have before its rows can be checked (a name or an athlete ID as well). */
const NEEDS: Record<string, string[]> = { results: ["date", "event", "mark"], roster: ["sex"], workouts: ["date", "workout_type"], mileage: ["week_start", "miles"] };
const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;

const FIELD_LABELS: Record<string, string> = {
  code: "Athlete ID", full_name: "Full Name", first_name: "First Name", last_name: "Last Name", sex: "Boys / Girls",
  grad_year: "Grad Year", event_group: "Event Group", active: "Active?", date: "Date", event: "Event", mark: "Time",
  meet: "Meet", wind: "Wind", timing: "Timing (Hand/FAT)", venue: "Venue (Indoor/Outdoor/XC)", round: "Round", notes: "Notes",
  workout_type: "Workout Type", description: "Description", distance_m: "Rep Distance (m)", rep_times: "Rep Times",
  rest_min: "Rest (min)", start: "Start", fatigue: "Fatigue 1-5", effort: "Effort %", conditions: "Conditions", target_time: "Target Time",
  week_start: "Week Starting", miles: "Miles", how_measured: "How Measured",
};

/** CSV or Excel. onSeason: the file turned out to be an Athletic.net season page, which the other import reads. */
export default function ImportSpreadsheet({ onSeason }: { onSeason: (text: string) => void }) {
  const [kind, setKind] = useState("results");
  const [file, setFile] = useState<File | null>(null);
  const [pasted, setPasted] = useState("");
  const [fileKey, setFileKey] = useState(0);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [mapping, setMapping] = useState<Record<string, number | null>>({});
  const [checked, setChecked] = useState<Result | null>(null);  // what importing would do
  const [done, setDone] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const missing = (m: Record<string, number | null>, k = kind) => [
    ...NEEDS[k].filter((f) => m[f] == null).map((f) => FIELD_LABELS[f]),
    ...(["code", "full_name", "first_name"].some((f) => m[f] != null) ? [] : ["Full Name"]),
  ];

  function form(f: File, k: string, extra: Record<string, string> = {}, sheet?: string | null) {
    const fd = new FormData();
    fd.append("kind", k);
    fd.append("file", f);
    if (sheet) fd.append("sheet", sheet);
    for (const [key, v] of Object.entries(extra)) fd.append(key, v);
    return fd;
  }

  const send = (f: File, k: string, m: Record<string, number | null>, dry: boolean, sheet?: string | null) =>
    api<Result>("/imports/commit", { method: "POST", body: form(f, k, { mapping: JSON.stringify(m), dry_run: String(dry) }, sheet) });

  /** Read the file and, when its columns are clear, check every row right away. Nothing is saved. */
  async function read(f: File, k: string, sheet?: string) {
    setBusy(true); setError(""); setDone(null); setChecked(null); setPreview(null); setFile(f);
    try {
      // An Athletic.net season page saved as text: hand it to the season import, which reads that layout.
      if (/\.(txt|csv)$/i.test(f.name)) {
        const text = await f.text();
        if (looksLikeSeasonPage(text)) { onSeason(text); return; }
      }
      const p = await api<Preview>("/imports/preview", { method: "POST", body: form(f, k, {}, sheet) });
      setPreview(p); setMapping(p.suggested);
      if (missing(p.suggested, k).length === 0) setChecked(await send(f, k, p.suggested, true, p.sheet));
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  async function run(dry: boolean) {
    if (!file) return;
    setBusy(true); setError("");
    try {
      const r = await send(file, kind, mapping, dry, preview?.sheet);
      if (dry) setChecked(r);
      else { setDone(r); setPreview(null); setChecked(null); setPasted(""); setFile(null); setFileKey((n) => n + 1); }
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  function pickKind(k: string) {
    setKind(k); setDone(null); setChecked(null); setPreview(null); setError("");
    if (file) read(file, k);
  }

  function template() {
    const cell = (v: string) => (/[",]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);
    const url = URL.createObjectURL(new Blob([KINDS[kind].template.map((r) => r.map(cell).join(",")).join("\r\n") + "\r\n"], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url; a.download = `gressen-${kind}.csv`; a.click();
    URL.revokeObjectURL(url);
  }

  const lacking = preview ? missing(mapping) : [];
  const ready = checked ? checked.created + checked.updated : 0;
  const problems = (r: Result) => r.errors.length > 0 && (
    <div className="table-scroll"><table className="small">
      <thead><tr><th>Row</th><th>Problem</th></tr></thead>
      <tbody>{r.errors.map((e) => <tr key={e.row}><td>{e.row}</td><td>{e.message}</td></tr>)}</tbody>
    </table></div>
  );

  return (
    <div className="stack">
      <div className="panel stack" style={{ gap: 12 }}>
        <h2 style={{ margin: 0 }}>What&apos;s in the Sheet</h2>
        <div className="row">
          {Object.entries(KINDS).map(([k, v]) => (
            <label key={k} className="check"><input type="radio" name="kind" checked={kind === k} onChange={() => pickKind(k)} />{v.label}</label>
          ))}
        </div>
        <p className="muted small" style={{ margin: 0 }}>{KINDS[kind].help}</p>
        {KINDS[kind].template.length > 0 && (
          <div className="table-scroll"><table className="small">
            <thead><tr>{KINDS[kind].template[0].map((h) => <th key={h}>{h}</th>)}</tr></thead>
            <tbody>{KINDS[kind].template.slice(1).map((r, i) => <tr key={i} className="dim">{r.map((c, j) => <td key={j} className="nowrap">{c}</td>)}</tr>)}</tbody>
          </table></div>
        )}
        {KINDS[kind].template.length > 0 && <div className="row"><button type="button" className="secondary" onClick={template}>Download This Template</button>
          <span className="muted small">Delete the example rows, fill in your own, and bring it back here.</span></div>}
        <label>Paste the Cells, Headings Included
          <textarea rows={5} value={pasted} placeholder="Copy the cells in Excel or Google Sheets and paste here" style={{ width: "100%", fontFamily: "monospace" }}
            onChange={(e) => {
              const text = e.target.value;
              setPasted(text);
              if (text.includes("\n")) read(new File([text], "pasted.csv", { type: "text/csv" }), kind);
              else { setPreview(null); setChecked(null); setFile(null); }
            }} />
        </label>
        <label className="small" style={{ minWidth: 0, maxWidth: "100%" }}>Or Choose a File (Excel or CSV)
          <input key={fileKey} type="file" style={{ maxWidth: "100%" }} accept=".csv,.xlsx,.xlsm,.txt" onChange={(e) => { const f = e.target.files?.[0]; if (f) { setPasted(""); read(f, kind); } }} />
        </label>
        {busy && <p className="muted small" style={{ margin: 0 }}>Reading…</p>}
        {error && <div className="err" role="alert">{error}</div>}
      </div>

      {preview && (
        <div className="panel stack" style={{ gap: 12 }}>
          <div className="row between">
            <h2 style={{ margin: 0 }}>{checked ? `${plural(ready, "Row")} Ready to Import` : `${plural(preview.row_count, "Row")} Found`}</h2>
            {preview.sheets.length > 1 && (
              <label>Sheet
                <select value={preview.sheet ?? ""} onChange={(e) => file && read(file, kind, e.target.value)}>
                  {preview.sheets.map((s) => <option key={s}>{s}</option>)}
                </select>
              </label>
            )}
          </div>
          {lacking.length > 0 && <div className="warnbox">Choose which column has: {lacking.join(", ")}.</div>}
          {checked && (
            <p style={{ margin: 0 }}>
              {[`${checked.created} new`, checked.updated && (kind === "results" ? `${plural(checked.updated, "saved race")} given a real date` : `${checked.updated} updated`),
                checked.skipped && `${checked.skipped} skipped (already saved, or no time)`, checked.error_count && `${checked.error_count} with problems, which won't be imported`].filter(Boolean).join(", ")}.
              {Boolean(checked.athletes_added) && <> <b>{plural(checked.athletes_added ?? 0, "athlete")} will be added to your roster</b>: {checked.new_athletes?.slice(0, 12).join(", ")}{(checked.athletes_added ?? 0) > 12 && ` and ${(checked.athletes_added ?? 0) - 12} more`}.</>}
            </p>
          )}
          {checked && problems(checked)}
          <details open={lacking.length > 0}>
            <summary>Columns</summary>
            <div className="form" style={{ marginTop: 10 }}>
              {preview.fields.map((f) => (
                <label key={f}>{FIELD_LABELS[f] ?? f}
                  <select value={mapping[f] ?? ""} onChange={(e) => { setMapping({ ...mapping, [f]: e.target.value === "" ? null : Number(e.target.value) }); setChecked(null); }}>
                    <option value="">(Not in File)</option>
                    {preview.headers.map((h, i) => <option key={i} value={i}>{h || `Column ${i + 1}`}</option>)}
                  </select>
                </label>
              ))}
            </div>
            <div className="table-scroll" style={{ marginTop: 12 }}><table className="small">
              <thead><tr>{preview.headers.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
              <tbody>{preview.sample.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
            </table></div>
          </details>
          <div className="row">
            {checked
              ? <button disabled={busy || ready === 0} onClick={() => run(false)}>Import {plural(ready, "Row")}</button>
              : <button disabled={busy || lacking.length > 0} onClick={() => run(true)}>Check Rows</button>}
          </div>
        </div>
      )}

      {done && (
        <div className="panel">
          <h2>Import Finished</h2>
          <p className="ok" style={{ margin: 0 }}>
            {[`${done.created} new`, `${done.updated} updated`, `${done.skipped} skipped`, done.error_count && `${done.error_count} with problems`,
              done.athletes_added && `${plural(done.athletes_added, "athlete")} added to the roster`].filter(Boolean).join(", ")}.
          </p>
          {problems(done)}
          <FixDatesLink version={done.updated} />
          <p style={{ margin: "8px 0 0" }}><Link href="/roster">Go to Roster</Link></p>
        </div>
      )}
    </div>
  );
}
