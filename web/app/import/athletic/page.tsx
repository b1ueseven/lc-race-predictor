"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { api } from "@/lib/api";

type SeasonChoice = { kind: string; year: number; name: string; label: string; default?: boolean };
type Person = {
  name: string; grade: number | null; grad_year: number | null; status: "matched" | "ambiguous" | "new";
  athlete_id: number | null; athlete_name: string | null; candidates: { id: number; name: string }[];
  events: string[]; marks: number;
};
type Preview = {
  season: string; date_range: [string, string]; mark_count: number; warnings: string[];
  events: { header: string; event: string; athletes: number; marks: number }[];
  skipped: { header: string; reason: string }[]; athletes: Person[];
};
type Result = { season: string; created: number; replaced: number; already_entered: number; athletes_added: number;
  skipped_names: string[] };

function AthleticImport() {
  const [seasons, setSeasons] = useState<SeasonChoice[]>([]);
  const [season, setSeason] = useState("");
  const [sex, setSex] = useState("M");
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [choices, setChoices] = useState<Record<string, string>>({});
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<SeasonChoice[]>("/imports/athletic/seasons").then((s) => {
      setSeasons(s);
      const d = s.find((x) => x.default) ?? s[0];
      if (d) setSeason(`${d.kind}:${d.year}`);
    }).catch((err) => setError((err as Error).message));
  }, []);

  function body(extra: object = {}) {
    const [kind, year] = season.split(":");
    return { text, kind, year: Number(year), sex, ...extra };
  }

  function reset() { setPreview(null); setResult(null); }

  async function check() {
    setBusy(true); setError(""); setResult(null);
    try {
      const p = await api<Preview>("/imports/athletic/preview", { method: "POST", json: body() });
      setPreview(p);
      setChoices(Object.fromEntries(p.athletes.filter((a) => a.status !== "matched")
        .map((a) => [a.name, a.status === "new" ? "new" : ""])));
    } catch (err) { setError((err as Error).message); setPreview(null); } finally { setBusy(false); }
  }

  async function save() {
    setBusy(true); setError("");
    try {
      setResult(await api<Result>("/imports/athletic/commit", { method: "POST", json: body({ choices }) }));
      setPreview(null);
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  const toChoose = preview?.athletes.filter((a) => a.status !== "matched") ?? [];
  const matched = preview?.athletes.filter((a) => a.status === "matched") ?? [];
  const unanswered = toChoose.some((a) => !choices[a.name]);

  return (
    <div className="stack">
      <div>
        <h1>Paste a season from Athletic.net</h1>
        <p className="muted small" style={{ margin: 0 }}>
          On Athletic.net, open your team&apos;s season results for boys or girls, select the whole page, copy it and
          paste it below. Each athlete&apos;s races stay in order, but the page has no meet dates, so dates are spread
          through the season and marked as estimated. Pasting the same season again replaces what the last paste
          saved, so nothing is counted twice. Field events, relays (other than relay splits) and Unified or
          Ambulatory races are skipped.
        </p>
      </div>
      <div className="panel stack" style={{ gap: 12 }}>
        <div className="row">
          <label>Season
            <select value={season} onChange={(e) => { setSeason(e.target.value); reset(); }}>
              {seasons.map((s) => <option key={`${s.kind}:${s.year}`} value={`${s.kind}:${s.year}`}>{s.label}</option>)}
            </select>
          </label>
          <label className="check"><input type="radio" name="sex" checked={sex === "M"} onChange={() => { setSex("M"); reset(); }} />Boys</label>
          <label className="check"><input type="radio" name="sex" checked={sex === "F"} onChange={() => { setSex("F"); reset(); }} />Girls</label>
        </div>
        <textarea rows={10} value={text} placeholder={"100 Meters\nAge\tGr\tAthlete\tPB\tSB\n..."}
          onChange={(e) => { setText(e.target.value); reset(); }} style={{ width: "100%", fontFamily: "monospace" }} />
        <div className="row">
          <button disabled={!text.trim() || !season || busy} onClick={check}>Check paste</button>
        </div>
        {error && <div className="err">{error}</div>}
      </div>

      {preview && (
        <div className="panel stack" style={{ gap: 12 }}>
          <h2 style={{ margin: 0 }}>{preview.season} Season: {preview.mark_count} races found</h2>
          <p className="muted small" style={{ margin: 0 }}>
            Dates will be estimated between {preview.date_range[0]} and {preview.date_range[1]}.
            Events: {preview.events.map((e) => `${e.event} (${e.marks})`).join(", ") || "none"}.
            {preview.skipped.length > 0 && <> Skipped: {preview.skipped.map((s) => s.header).join(", ")}.</>}
          </p>
          {preview.warnings.map((w, i) => <div key={i} className="err">{w}</div>)}

          {toChoose.length > 0 && (
            <>
              <h3 style={{ margin: 0 }}>Not matched to your roster ({toChoose.length})</h3>
              <table className="small">
                <thead><tr><th>On Athletic.net</th><th>Grade</th><th>Events</th><th>Save as</th></tr></thead>
                <tbody>{toChoose.map((a) => (
                  <tr key={a.name}>
                    <td>{a.name}</td><td>{a.grade ?? ""}</td><td>{a.events.join(", ")}</td>
                    <td>
                      <select value={choices[a.name] ?? ""} onChange={(e) => setChoices({ ...choices, [a.name]: e.target.value })}>
                        {a.status === "ambiguous" && <option value="">Choose…</option>}
                        {a.candidates.map((c) => <option key={c.id} value={String(c.id)}>{c.name}</option>)}
                        <option value="new">Add to roster{a.grad_year ? ` (class of ${a.grad_year})` : ""}</option>
                        <option value="skip">Skip</option>
                      </select>
                    </td>
                  </tr>
                ))}</tbody>
              </table>
            </>
          )}

          <details>
            <summary>Matched to your roster ({matched.length})</summary>
            <table className="small">
              <thead><tr><th>On Athletic.net</th><th>Roster</th><th>Races</th></tr></thead>
              <tbody>{matched.map((a) => (
                <tr key={a.name}><td>{a.name}</td><td>{a.athlete_name}</td><td>{a.marks}</td></tr>
              ))}</tbody>
            </table>
          </details>

          <div className="row">
            <button disabled={busy || unanswered || preview.mark_count === 0} onClick={save}>Import {preview.mark_count} races</button>
            {unanswered && <span className="muted small">Choose who each name is first.</span>}
          </div>
        </div>
      )}

      {result && (
        <div className="panel">
          <h2>Import finished: {result.season} Season</h2>
          <p className="ok">
            {result.created} races saved
            {result.replaced > 0 && `, replacing ${result.replaced} from an earlier paste`}
            {result.already_entered > 0 && `; ${result.already_entered} were already entered and left as they were`}
            {result.athletes_added > 0 && `; ${result.athletes_added} athletes added to the roster`}.
          </p>
          {result.skipped_names.length > 0 && <p className="muted small">Skipped: {result.skipped_names.join(", ")}</p>}
          <p><Link href="/roster">Go to roster</Link></p>
        </div>
      )}
    </div>
  );
}

export default function Page() {
  return <Shell><AthleticImport /></Shell>;
}
