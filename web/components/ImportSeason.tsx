"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { FixDatesLink } from "@/components/FixDatesLink";
import { api } from "@/lib/api";
import { detectSeason } from "@/lib/athletic";
import { longDate, sexLabel, usDate } from "@/lib/format";

type SeasonChoice = { kind: string; year: number; name: string; label: string; default?: boolean };
type Person = {
  name: string; sex?: string; grade: number | null; grad_year: number | null; status: "matched" | "likely" | "ambiguous" | "new"; other_sex: boolean; graduated: boolean;
  athlete_id: number | null; athlete_name: string | null; candidates: { id: number; name: string }[];
  events: string[]; marks: number;
};
type Preview = {
  sex: "M" | "F"; sex_found: boolean;
  new_races: number; saved_before: number; real_dates: number; estimated_dates: number; better_dates: number; corrected: number; removed: number;
  last_pasted: string | null; new_meets: { date: string; name: string }[]; meets_on_page: number; meets_known: number;
  season: string; counts: Record<string, number>; date_range: [string, string]; dated?: boolean; mark_count: number; warnings: string[];
  events: { header: string; event: string; athletes: number; marks: number }[];
  skipped: { header: string; reason: string }[]; athletes: Person[];
};
type Result = { season: string; sex: "M" | "F"; created: number; unchanged: number; already_entered: number; athletes_added: number;
  real_dates: number; estimated_dates: number; better_dates: number; corrected: number; removed: number; skipped_names: string[]; both?: boolean };

const plural = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
const DONE_BEFORE = "season-pasted";  // this browser has imported a season, so the steps start folded

/** A season copied from the team's Athletic.net page. handed: a season page the coach picked under Spreadsheet instead. */
export default function ImportSeason({ handed = "" }: { handed?: string }) {
  const [seasons, setSeasons] = useState<SeasonChoice[]>([]);
  const [season, setSeason] = useState("");
  const [autoSeason, setAutoSeason] = useState(true);
  const [sex, setSex] = useState("");  // "": go by which side of the roster the names are on
  const [steps, setSteps] = useState(true);
  const asked = useRef(0);
  const [text, setText] = useState(handed);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [choices, setChoices] = useState<Record<string, string>>({});
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [fileKey, setFileKey] = useState(0);

  useEffect(() => { try { if (localStorage.getItem(DONE_BEFORE)) setSteps(false); } catch { /* private window */ } }, []);
  useEffect(() => {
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

  function body(as: string, extra: object = {}) {
    const [kind, year] = season.split(":");
    return { text, kind, year: Number(year), sex: as, ...extra };
  }

  function applyText(t: string) { setText(t); setSex(""); setResult(null); }

  /** Empty the paste box and file picker; the next paste picks its own season again. */
  function clearInput() { setText(""); setSex(""); setFileKey((k) => k + 1); setAutoSeason(true); setPreview(null); setError(""); }

  // Read the page as soon as it's pasted, and again when the season or side changes.
  useEffect(() => {
    const mine = ++asked.current;
    setPreview(null);
    if (!text.trim() || !season) return;
    setError("");
    const wait = setTimeout(async () => {
      setBusy(true);
      try {
        const p = await api<Preview>("/imports/athletic/preview", { method: "POST", json: body(sex || "auto") });
        if (mine !== asked.current) return;
        setPreview(p);
        setChoices(Object.fromEntries(p.athletes.filter((a) => a.status !== "matched")
          .map((a) => [a.name, a.status === "new" ? (a.graduated ? "skip" : "new") : a.status === "likely" ? String(a.candidates[0].id) : ""])));
      } catch (err) { if (mine === asked.current) setError((err as Error).message); } finally { if (mine === asked.current) setBusy(false); }
    }, 350);
    return () => clearTimeout(wait);
  }, [text, season, sex]);

  async function save() {
    setBusy(true); setError("");
    try {
      const done = await api<Result>("/imports/athletic/commit", { method: "POST", json: body(sex || preview!.sex, { choices }) });
      setResult({ ...done, both: preview!.dated });
      clearInput(); setSteps(false);
      try { localStorage.setItem(DONE_BEFORE, "1"); } catch { /* private window */ }
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  const toChoose = preview?.athletes.filter((a) => a.status !== "matched") ?? [];
  const matched = preview?.athletes.filter((a) => a.status === "matched") ?? [];
  const askSex = Boolean(preview && !preview.sex_found && !sex && !preview.dated);
  const side = sex || preview?.sex || "";
  const nothing = preview !== null && !preview.new_races && !preview.better_dates && !preview.corrected && !preview.removed;
  const days = Array.from(new Set(preview?.new_meets.map((m) => m.date) ?? []));
  const mixed = new Set((preview?.athletes ?? []).map((a) => a.sex)).size > 1;
  const unanswered = toChoose.some((a) => !choices[a.name]);

  return (
    <div className="stack">
      <div className="panel stack" style={{ gap: 12 }}>
        <div>
          <h2 style={{ margin: 0 }}>Paste the Season</h2>
          <p className="muted small" style={{ margin: "4px 0 0" }}>One team at a time, boys or girls. Paste the same page again after each meet to add only what&apos;s new.</p>
        </div>
        <details open={steps} onToggle={(e) => setSteps(e.currentTarget.open)}>
          <summary>How to Copy It from Athletic.net</summary>
          <ol style={{ margin: "8px 0 0", paddingLeft: 20, lineHeight: 1.6 }}>
            <li>Open your <strong>team page</strong> on Athletic.net.</li>
            <li>Click <strong>Reports</strong>, then <strong>Event Progress</strong>. This report needs Athletic.net&apos;s paid Team Supporter plan. Without it, use <Link href="/import?from=meet">One Meet&apos;s Results</Link>.</li>
            <li>Check the <strong>season</strong> at the top, and choose boys or girls.</li>
            <li>Press <strong>Ctrl+A</strong> (Cmd+A on a Mac) to select the whole page, then copy. The list of meets at the bottom gives the dates, so include it.</li>
            <li>Paste below.</li>
          </ol>
        </details>
        <textarea rows={7} value={text} placeholder={"Paste here"} aria-label="Copied season page"
          onChange={(e) => applyText(e.target.value)} style={{ width: "100%", fontFamily: "monospace" }} />
        <div className="row level">
          <label>Season
            <select value={season} onChange={(e) => { setSeason(e.target.value); setAutoSeason(false); setResult(null); }}>
              {seasons.map((s) => <option key={`${s.kind}:${s.year}`} value={`${s.kind}:${s.year}`}>{s.label}</option>)}
            </select>
          </label>
          <label className="check"><input type="radio" name="sex" checked={side === "M" && !askSex} onChange={() => setSex("M")} />Boys</label>
          <label className="check"><input type="radio" name="sex" checked={side === "F" && !askSex} onChange={() => setSex("F")} />Girls</label>
          <label className="small" style={{ minWidth: 0, maxWidth: "100%" }}>Or Choose a Saved File
            <input key={fileKey} type="file" style={{ maxWidth: "100%" }} accept=".txt,.csv,text/plain" onChange={async (e) => {
              const f = e.target.files?.[0];
              if (f) applyText(await f.text());
            }} />
          </label>
          {text && <button type="button" className="secondary" disabled={busy} onClick={() => { clearInput(); setResult(null); }}>Clear</button>}
        </div>
        {busy && <p className="muted small" style={{ margin: 0 }}>Reading…</p>}
        <details className="small">
          <summary>What Gets Imported</summary>
          <ul style={{ margin: "6px 0 0", paddingLeft: 20, lineHeight: 1.6 }}>
            <li>Running events and relay splits. Field events, full relays and Unified, Ambulatory or Wheelchair races are skipped.</li>
            <li>The page lists the season&apos;s meets but not which race was at which one. The first time, races go on the likeliest meet days and are marked &quot;est.&quot;</li>
            <li>After that, a new race gets its real date whenever there has been one meet day since your last paste. Pasting after every meet keeps the dates real.</li>
            <li>Dates you&apos;ve corrected are kept.</li>
            <li>Cross country works too: paste the team&apos;s <strong>Season Bests</strong> or <strong>Results Grid</strong> page. Those have real dates. 5K, 6K and 8K races are imported.</li>
            <li>Athletes who have already graduated are skipped unless they&apos;re on your roster or you add them.</li>
          </ul>
        </details>
        {error && <div className="err">{error}</div>}
      </div>

      {preview && (
        <div className="panel stack" style={{ gap: 12 }}>
          <h2 style={{ margin: 0 }}>
            {preview.season}{mixed ? "" : ` ${sexLabel(preview.sex)}`}: {nothing ? "Nothing New" : preview.new_races ? plural(preview.new_races, "New Race") : "Updates Found"}
          </h2>
          {askSex && (
            <div className="warnbox">
              None of these athletes are on your roster yet, so Gressen can&apos;t tell which team this is.{" "}
              <button type="button" className="secondary" onClick={() => setSex("M")}>Boys</button>{" "}
              <button type="button" className="secondary" onClick={() => setSex("F")}>Girls</button>
            </div>
          )}
          {!preview.dated && preview.new_races > 0 && (
            <p style={{ margin: 0 }}>
              {preview.real_dates > 0 && <><b>{plural(preview.real_dates, "race")} with a real date</b>{days.length === 1 && <> from {usDate(days[0])}{preview.new_meets.length === 1 && `, ${preview.new_meets[0].name}`}</>}. </>}
              {preview.estimated_dates > 0 && <><b>{plural(preview.estimated_dates, "race")} with an estimated date</b>, {
                days.length > 1 && preview.last_pasted ? `because there have been ${days.length} meet days since you last pasted on ${longDate(preview.last_pasted)}`
                  : preview.meets_known ? `on the likeliest of the season's ${plural(preview.meets_known, "meet")}`
                    : `spread between ${usDate(preview.date_range[0])} and ${usDate(preview.date_range[1])}. The list of meets at the bottom of the page is missing. Copy the whole page for closer dates`}. </>}
            </p>
          )}
          {(preview.better_dates > 0 || preview.corrected > 0 || preview.removed > 0) && (
            <p style={{ margin: 0 }}>
              {[preview.better_dates && `${plural(preview.better_dates, "saved race")} ${preview.better_dates === 1 ? "gets" : "get"} a closer date`,
                preview.corrected && `${plural(preview.corrected, "time")} corrected on Athletic.net`,
                preview.removed && `${plural(preview.removed, "race")} no longer on the page will be removed`].filter(Boolean).join(". ")}.
            </p>
          )}
          <p style={{ margin: 0 }}>
            {plural(preview.athletes.length, "athlete")}: {preview.counts.matched} matched to your roster
            {preview.counts.likely > 0 && `, ${preview.counts.likely} likely ${preview.counts.likely === 1 ? "match" : "matches"} to confirm`}
            {preview.counts.ambiguous > 0 && `, ${preview.counts.ambiguous} to choose`}
            {preview.counts.new - preview.counts.graduated_new > 0 && `, ${preview.counts.new - preview.counts.graduated_new} not on your roster yet (they'll be added)`}
            {preview.counts.graduated_new > 0 && `, ${preview.counts.graduated_new} already graduated (skipped unless you add them)`}.
            {preview.saved_before > 0 && ` ${plural(preview.saved_before, "race")} already saved.`}
          </p>
          <p className="muted small" style={{ margin: 0 }}>
            {preview.dated && "Race dates come from the page. "}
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

          {(!nothing || toChoose.length > 0) && <div className="row">
            <button disabled={busy || unanswered || askSex || preview.mark_count === 0} onClick={save}>{preview.new_races ? `Import ${plural(preview.new_races, "Race")}` : nothing ? "Save" : "Save Updates"}</button>
            {askSex ? <span className="muted small">Choose boys or girls first.</span> : unanswered && <span className="muted small">Choose who each name is first.</span>}
          </div>}
        </div>
      )}

      {result && (
        <div className="panel">
          <h2>Import Finished: {result.season}</h2>
          <p className="ok">
            {[result.created && `${plural(result.created, "race")} added`, result.better_dates && `${plural(result.better_dates, "race")} given a closer date`,
              result.corrected && `${plural(result.corrected, "time")} corrected`, result.removed && `${plural(result.removed, "race")} removed`,
              result.athletes_added && `${plural(result.athletes_added, "athlete")} added to the roster`].filter(Boolean).join(", ") || "Nothing needed changing"}.
          </p>
          {!result.both && <p style={{ margin: 0 }}>Other team to do? Paste the {result.sex === "M" ? "girls" : "boys"} page above.</p>}
          <FixDatesLink version={result.created + result.better_dates} />
          {result.skipped_names.length > 0 && <p className="muted small">Skipped: {result.skipped_names.join(", ")}</p>}
          <p><Link href="/roster">Go to Roster</Link></p>
        </div>
      )}
    </div>
  );
}
