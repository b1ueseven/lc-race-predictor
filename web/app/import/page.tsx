"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import Shell from "@/components/Shell";
import { api } from "@/lib/api";
import { looksLikeSeasonPage, PASTE_KEY } from "@/lib/athletic";

type Preview = {
  sheets: string[]; sheet: string | null; headers: string[]; row_count: number;
  sample: (string | null)[][]; fields: string[]; suggested: Record<string, number | null>;
};
type Result = { created: number; updated: number; skipped: number; error_count: number; dry_run: boolean;
  errors: { row: number; message: string }[] };

const KINDS: Record<string, { label: string; help: string }> = {
  roster: { label: "Roster", help: "One row per athlete: name (or first and last), Boys/Girls, grad year, event group. Re-importing updates athletes instead of duplicating them." },
  results: { label: "Past Race Results", help: "One row per race: athlete name or ID, date, event, time, and optionally meet, wind, timing (Hand/FAT) and venue (indoor, XC). DNF/DNS rows are skipped; duplicates are ignored." },
  workouts: { label: "Workout Log", help: "The Log tab of the 2027 workout log sheet (or the same columns). Example rows are skipped." },
  mileage: { label: "Weekly Mileage", help: "The Mileage tab of the workout log sheet." },
};

const FIELD_LABELS: Record<string, string> = {
  code: "Athlete ID", full_name: "Full Name", first_name: "First Name", last_name: "Last Name", sex: "Boys / Girls",
  grad_year: "Grad Year", event_group: "Event Group", active: "Active?", date: "Date", event: "Event", mark: "Time",
  meet: "Meet", wind: "Wind", timing: "Timing (Hand/FAT)", venue: "Venue (Indoor/Outdoor/XC)", round: "Round", notes: "Notes",
  workout_type: "Workout Type", description: "Description", distance_m: "Rep Distance (m)", rep_times: "Rep Times",
  rest_min: "Rest (min)", start: "Start", fatigue: "Fatigue 1-5", effort: "Effort %", conditions: "Conditions", target_time: "Target Time",
  week_start: "Week Starting", miles: "Miles", how_measured: "How Measured",
};

function ImportPage() {
  const router = useRouter();
  const [kind, setKind] = useState("roster");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [mapping, setMapping] = useState<Record<string, number | null>>({});
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function form(extra: Record<string, string> = {}, sheet?: string | null) {
    const fd = new FormData();
    fd.append("kind", kind);
    fd.append("file", file as File);
    if (sheet) fd.append("sheet", sheet);
    for (const [k, v] of Object.entries(extra)) fd.append(k, v);
    return fd;
  }

  async function loadPreview(sheet?: string) {
    if (!file) return;
    setBusy(true); setError(""); setResult(null);
    try {
      // An Athletic.net season page saved as text: hand it to the season import, which reads that layout.
      if (/\.(txt|csv)$/i.test(file.name)) {
        const text = await file.text();
        if (looksLikeSeasonPage(text)) {
          sessionStorage.setItem(PASTE_KEY, text);
          router.push("/import/athletic");
          return;
        }
      }
      const p = await api<Preview>("/imports/preview", { method: "POST", body: form({}, sheet) });
      setPreview(p);
      setMapping(p.suggested);
    } catch (err) { setError((err as Error).message); setPreview(null); } finally { setBusy(false); }
  }

  async function run(dry: boolean) {
    setBusy(true); setError("");
    try {
      const r = await api<Result>("/imports/commit", { method: "POST",
        body: form({ mapping: JSON.stringify(mapping), dry_run: String(dry) }, preview?.sheet) });
      setResult(r);
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  return (
    <div className="stack">
      <div>
        <h1>Import from a Spreadsheet</h1>
        <p className="muted small" style={{ margin: 0 }}>CSV or Excel (.xlsx). You&apos;ll match columns and check the rows before anything is saved.</p>
      </div>
      <div className="panel row between" style={{ gap: 12 }}>
        <div>
          <strong>Results from Athletic.net?</strong>
          <p className="muted small" style={{ margin: 0 }}>On your team page, open Reports, then Event Progress. Copy it (or save it as a .txt file) and import it in one step.</p>
        </div>
        <Link href="/import/athletic"><button>Import an Athletic.net Season</button></Link>
      </div>
      <div className="panel stack" style={{ gap: 12 }}>
        <div className="row">
          {Object.entries(KINDS).map(([k, v]) => (
            <label key={k} className="check"><input type="radio" name="kind" checked={kind === k}
              onChange={() => { setKind(k); setPreview(null); setResult(null); }} />{v.label}</label>
          ))}
        </div>
        <p className="muted small" style={{ margin: 0 }}>{KINDS[kind].help}</p>
        <div className="row">
          <input type="file" accept=".csv,.xlsx,.xlsm,.txt" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setPreview(null); setResult(null); }} />
          <button disabled={!file || busy} onClick={() => loadPreview()}>Read File</button>
        </div>
        {error && <div className="err">{error}</div>}
      </div>

      {preview && (
        <div className="panel stack" style={{ gap: 12 }}>
          <div className="row between">
            <h2 style={{ margin: 0 }}>Match Columns ({preview.row_count} rows)</h2>
            {preview.sheets.length > 1 && (
              <label>Sheet
                <select value={preview.sheet ?? ""} onChange={(e) => loadPreview(e.target.value)}>
                  {preview.sheets.map((s) => <option key={s}>{s}</option>)}
                </select>
              </label>
            )}
          </div>
          <div className="form">
            {preview.fields.map((f) => (
              <label key={f}>{FIELD_LABELS[f] ?? f}
                <select value={mapping[f] ?? ""} onChange={(e) => setMapping({ ...mapping, [f]: e.target.value === "" ? null : Number(e.target.value) })}>
                  <option value="">(Not in File)</option>
                  {preview.headers.map((h, i) => <option key={i} value={i}>{h || `Column ${i + 1}`}</option>)}
                </select>
              </label>
            ))}
          </div>
          <div style={{ overflowX: "auto" }}>
            <div className="table-scroll"><table className="small">
              <thead><tr>{preview.headers.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
              <tbody>{preview.sample.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody>
            </table></div>
          </div>
          <div className="row">
            <button className="secondary" disabled={busy} onClick={() => run(true)}>Check Rows</button>
            <button disabled={busy} onClick={() => run(false)}>Import</button>
          </div>
        </div>
      )}

      {result && (
        <div className="panel">
          <h2>{result.dry_run ? "Check results (nothing saved yet)" : "Import finished"}</h2>
          <p className={result.error_count ? "" : "ok"}>
            {result.created} new, {result.updated} updated, {result.skipped} skipped, {result.error_count} with problems.
          </p>
          {result.errors.length > 0 && (
            <div className="table-scroll"><table className="small">
              <thead><tr><th>Row</th><th>Problem</th></tr></thead>
              <tbody>{result.errors.map((e) => <tr key={e.row}><td>{e.row}</td><td>{e.message}</td></tr>)}</tbody>
            </table></div>
          )}
          {!result.dry_run && <p><Link href="/roster">Go to roster</Link></p>}
        </div>
      )}
    </div>
  );
}

export default function Page() {
  return <Shell><ImportPage /></Shell>;
}
