"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { api } from "@/lib/api";
import { detectSeason, PASTE_KEY } from "@/lib/athletic";
import { sexLabel, usDate } from "@/lib/format";

type SeasonChoice = { kind: string; year: number; name: string; label: string; default?: boolean };
type Person = {
  name: string; sex?: string; grade: number | null; grad_year: number | null; status: "matched" | "likely" | "ambiguous" | "new"; other_sex: boolean; graduated: boolean;
  athlete_id: number | null; athlete_name: string | null; candidates: { id: number; name: string }[];
  events: string[]; marks: number;
};
type Preview = {
  season: string; counts: Record<string, number>; date_range: [string, string]; dated?: boolean; mark_count: number; warnings: string[];
  events: { header: string; event: string; athletes: number; marks: number }[];
  skipped: { header: string; reason: string }[]; athletes: Person[];
};
type Result = { season: string; created: number; replaced: number; already_entered: number; athletes_added: number;
  skipped_names: string[] };

function AthleticImport() {
  const [seasons, setSeasons] = useState<SeasonChoice[]>([]);
  const [season, setSeason] = useState("");
  const [autoSeason, setAutoSeason] = useState(true);
  const [sex, setSex] = useState("M");
  const [text, setText] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [choices, setChoices] = useState<Record<string, string>>({});
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [fileKey, setFileKey] = useState(0);

  useEffect(() => {
    // A season page uploaded on the main Import screen arrives here.
    const handed = sessionStorage.getItem(PASTE_KEY);
    if (handed) { sessionStorage.removeItem(PASTE_KEY); setText(handed); }
    api<SeasonChoice[]>("/imports/athletic/seasons").then((s) => {
      setSeasons(s);
      const d = s.find((x) => x.default) ?? s[0];
      if (d) setSeason((cur) => cur || `${d.kind}:${d.year}`);
    }).catch((err) => setError((err as Error).message));
  }, []);

  // Until the coach picks a season, follow the one named in the page title ("2026 Outdoor Event Progress").
  useEffect(() => {
    if (!autoSeason) return;
    let fromPage = detectSeason(text);
    if (fromPage === "xc:latest") {
      const xc = seasons.find((x) => x.kind === "xc");  // newest first
      fromPage = xc ? `xc:${xc.year}` : null;
    }
    if (fromPage && seasons.some((x) => `${x.kind}:${x.year}` === fromPage)) setSeason(fromPage);
  }, [text, seasons, autoSeason]);

  function applyText(t: string) { setText(t); reset(); }

  function body(extra: object = {}) {
    const [kind, year] = season.split(":");
    return { text, kind, year: Number(year), sex, ...extra };
  }

  function reset() { setPreview(null); setResult(null); }

  /** Empty the paste box and file picker; the next paste picks its own season again. */
  function clearInput() { setText(""); setFileKey((k) => k + 1); setAutoSeason(true); setPreview(null); setError(""); }

  async function check() {
    setBusy(true); setError(""); setResult(null);
    try {
      const p = await api<Preview>("/imports/athletic/preview", { method: "POST", json: body() });
      setPreview(p);
      setChoices(Object.fromEntries(p.athletes.filter((a) => a.status !== "matched")
        .map((a) => [a.name, a.status === "new" ? (a.graduated ? "skip" : "new") : a.status === "likely" ? String(a.candidates[0].id) : ""])));
    } catch (err) { setError((err as Error).message); setPreview(null); } finally { setBusy(false); }
  }

  async function save() {
    setBusy(true); setError("");
    try {
      setResult(await api<Result>("/imports/athletic/commit", { method: "POST", json: body({ choices }) }));
      clearInput();
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  const toChoose = preview?.athletes.filter((a) => a.status !== "matched") ?? [];
  const matched = preview?.athletes.filter((a) => a.status === "matched") ?? [];
  const mixed = new Set((preview?.athletes ?? []).map((a) => a.sex)).size > 1;
  const unanswered = toChoose.some((a) => !choices[a.name]);

  return (
    <div className="stack">
      <div>
        <h1>Import a Season from Athletic.net</h1>
        <p className="muted small" style={{ margin: 0 }}>One season, boys or girls, in one step.</p>
      </div>
      <div className="panel stack" style={{ gap: 8 }}>
        <h2 style={{ margin: 0 }}>How to Copy It from Athletic.net</h2>
        <ol style={{ margin: 0, paddingLeft: 20, lineHeight: 1.6 }}>
          <li>Open your <strong>team page</strong> on Athletic.net.</li>
          <li>Click <strong>Reports</strong>, then <strong>Event Progress</strong>.</li>
          <li>Check that the <strong>season</strong> at the top is the one you want, and choose boys or girls.</li>
          <li>Select all the athletes and events you want (Ctrl+A or Cmd+A selects the whole page) and copy.</li>
          <li>Paste below, or save it as a .txt file and choose that file. Then pick Boys or Girls here and click Check paste.</li>
        </ol>
        <details className="small">
          <summary>What Gets Imported</summary>
          <ul style={{ margin: "6px 0 0", paddingLeft: 20, lineHeight: 1.6 }}>
            <li>Running events and relay splits. Field events, full relays and Unified, Ambulatory or Wheelchair races are skipped.</li>
            <li>The season is read from the page title (for example &quot;2026 Outdoor Event Progress&quot;).</li>
            <li>An Event Progress page has no meet dates, so each athlete&apos;s races keep their order and get estimated dates through the season.</li>
            <li>Cross country works too: paste the team&apos;s <strong>Season Bests</strong> or <strong>Results Grid</strong> page. Those have real meet dates, which are kept. 5K, 6K and 8K races are imported.</li>
            <li>Pasting the same season again replaces the last paste, so nothing is counted twice.</li>
            <li>Athletes who have already graduated are skipped unless they&apos;re on your roster or you add them.</li>
          </ul>
        </details>
      </div>
      <div className="panel stack" style={{ gap: 12 }}>
        <div className="row">
          <label>Season
            <select value={season} onChange={(e) => { setSeason(e.target.value); setAutoSeason(false); reset(); }}>
              {seasons.map((s) => <option key={`${s.kind}:${s.year}`} value={`${s.kind}:${s.year}`}>{s.label}</option>)}
            </select>
          </label>
          <label className="check"><input type="radio" name="sex" checked={sex === "M"} onChange={() => { setSex("M"); reset(); }} />Boys</label>
          <label className="check"><input type="radio" name="sex" checked={sex === "F"} onChange={() => { setSex("F"); reset(); }} />Girls</label>
        </div>
        <textarea rows={10} value={text} placeholder={"100 Meters\nAge\tGr\tAthlete\tPB\tSB\n..."}
          onChange={(e) => applyText(e.target.value)} style={{ width: "100%", fontFamily: "monospace" }} />
        <div className="row">
          <span className="muted small">Or from a file:</span>
          <input key={fileKey} type="file" accept=".txt,.csv,text/plain" onChange={async (e) => {
            const f = e.target.files?.[0];
            if (f) applyText(await f.text());
          }} />
        </div>
        <div className="row">
          <button disabled={!text.trim() || !season || busy} onClick={check}>Check Paste</button>
          <button type="button" className="secondary" disabled={!text || busy} onClick={() => { clearInput(); setResult(null); }}>Clear</button>
        </div>
        {error && <div className="err">{error}</div>}
      </div>

      {preview && (
        <div className="panel stack" style={{ gap: 12 }}>
          <h2 style={{ margin: 0 }}>{preview.season}: {preview.mark_count} races found</h2>
          <p style={{ margin: 0 }}>
            {preview.athletes.length} athletes: {preview.counts.matched} matched to your roster
            {preview.counts.likely > 0 && `, ${preview.counts.likely} likely ${preview.counts.likely === 1 ? "match" : "matches"} to confirm`}
            {preview.counts.ambiguous > 0 && `, ${preview.counts.ambiguous} to choose`}
            {preview.counts.new - preview.counts.graduated_new > 0 && `, ${preview.counts.new - preview.counts.graduated_new} not on your roster yet (they'll be added)`}
            {preview.counts.graduated_new > 0 && `, ${preview.counts.graduated_new} already graduated (skipped unless you add them)`}.
          </p>
          <p className="muted small" style={{ margin: 0 }}>
            {preview.dated ? "Race dates come from the page. " : `Dates will be estimated between ${usDate(preview.date_range[0])} and ${usDate(preview.date_range[1])}. `}
            Events: {preview.events.map((e) => `${e.event} (${e.marks})`).join(", ") || "none"}.
            {preview.skipped.length > 0 && <> Skipped: {preview.skipped.map((s) => s.header).join(", ")}.</>}
          </p>
          {mixed && <p className="muted small" style={{ margin: 0 }}>Boys and girls both come from this page (Mens and Womens), whichever is picked above.</p>}
          {preview.warnings.map((w, i) => <div key={i} className="err">{w}</div>)}

          {toChoose.length > 0 && (
            <>
              <h3 style={{ margin: 0 }}>Check These Names ({toChoose.length})</h3>
              <table className="small">
                <thead><tr><th>On Athletic.net</th><th>Grade</th><th>Events</th><th>Save As</th></tr></thead>
                <tbody>{toChoose.map((a) => (
                  <tr key={a.name}>
                    <td>{a.name}{mixed && <span className="muted"> · {sexLabel(a.sex ?? "M")}</span>}</td><td>{a.grade ?? ""}</td><td>{a.events.join(", ")}</td>
                    <td>
                      <select value={choices[a.name] ?? ""} onChange={(e) => setChoices({ ...choices, [a.name]: e.target.value })}>
                        {a.status === "ambiguous" && <option value="">Choose…</option>}
                        {a.status === "likely" && <option disabled>Likely the Same Athlete:</option>}
                        {a.candidates.map((c) => <option key={c.id} value={String(c.id)}>{c.name}</option>)}
                        <option value="new">{a.graduated ? `Add as graduated (class of ${a.grad_year})` : `Add to roster${a.grad_year ? ` (class of ${a.grad_year})` : ""}`}</option>
                        <option value="skip">{a.graduated ? "Skip (graduated)" : "Skip"}</option>
                      </select>
                    </td>
                  </tr>
                ))}</tbody>
              </table>
            </>
          )}

          <details>
            <summary>Matched to Your Roster ({matched.length})</summary>
            <table className="small">
              <thead><tr><th>On Athletic.net</th><th>Roster</th><th>Races</th></tr></thead>
              <tbody>{matched.map((a) => (
                <tr key={a.name}><td>{a.name}{mixed && <span className="muted"> · {sexLabel(a.sex ?? "M")}</span>}</td>
                  <td>{a.athlete_name}{a.other_sex && <span className="muted"> (listed under the other team on your roster)</span>}</td>
                  <td>{a.marks}</td></tr>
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
          <h2>Import Finished: {result.season}</h2>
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
