"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { HowItWorks } from "@/components/HowItWorks";
import { PageTop } from "@/components/PageTop";
import Shell, { useMe } from "@/components/Shell";
import { api, TrackCompare, TrackRace, TrackRecord } from "@/lib/api";
import { BY_ATHLETE, DATA } from "@/lib/front-numbers";
import { eventName, fmtTime, shortDate, timeDiff, windClass } from "@/lib/format";

const EVENTS = ["100m", "200m", "400m", "800m", "1600m"];
const LAST_RACED = {
  later: "Earlier This Season",
  opener: "In a Previous Season",
  new: "Never, or Over a Year Ago",
} as const;

const GRADES: Record<string, string> = { "9": "Freshmen", "10": "Sophomores", "11": "Juniors", "12": "Seniors" };
const SEXES: Record<string, string> = { M: "Boys", F: "Girls" };
const SPEEDS: Record<string, string> = { fast: "Fastest Third", middle: "Middle Third", slow: "Slowest Third" };
const FEW = 30;  // races; fewer than this and one odd race moves the numbers

const count = (n: number, word: string) => `${n.toLocaleString("en-US")} ${word}${n === 1 ? "" : "s"}`;
const secs = (n: number | null) => (n === null ? "–" : `${n.toFixed(2)} s`);
const pct = (n: number | null, places = 0) => (n === null ? "–" : `${n.toFixed(places)}%`);
function TrackRecordPage() {
  const demo = !!useMe()?.demo_today;
  const [data, setData] = useState<TrackRecord | null>(null);
  const [f, setF] = useState({ season_id: "", sex: "", event: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let current = true;  // a slower, older answer never replaces the newest one
    setLoading(true); setError("");
    const query = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();
    api<TrackRecord>(`/track-record${query ? `?${query}` : ""}`)
      .then((d) => { if (current) setData(d); })
      .catch((e) => { if (current) setError((e as Error).message); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [f]);

  const filtered = Boolean(f.season_id || f.sex || f.event);
  const nothing = data !== null && data.overall.races === 0;
  return (
    <div className="stack">
      <PageTop title="Track Record" sub="How close Gressen&apos;s predictions come to what your athletes actually run." />
      <div>
        {demo && (
          <p className="warnbox" style={{ margin: "0 0 10px" }}>
            The demo team&apos;s races are made up. See how Gressen does on <Link href="/welcome#accuracy">real high school races</Link>.
          </p>
        )}
        <HowItWorks>
          <p style={{ margin: "0 0 8px" }}>
            <b>What&apos;s checked:</b> every logged 100m, 200m, 400m, 800m and 1600m, against Gressen&apos;s Current Fitness prediction
            using only what was logged for earlier days. Graduated athletes count too. Races with nothing earlier to predict from are
            left out{data && data.not_predicted > 0 ? ` (${data.not_predicted.toLocaleString("en-US")} here)` : ""}. Hand times get the usual sprint conversion.
          </p>
          <p style={{ margin: "0 0 8px" }}>
            <b>Average miss:</b> how far off predictions are, whether the athlete ran faster or slower. With events mixed it&apos;s a
            percentage of the race time, since two seconds means much more in a 200m than in a 1600m.
          </p>
          <p style={{ margin: "0 0 8px" }}>
            <b>In range:</b> the athlete&apos;s time landed inside the likely range, which is set so about {data?.range_pct ?? 80}% of races should.
          </p>
          <p style={{ margin: 0 }}>
            <b>Looking back:</b> past races are checked with today&apos;s version of Gressen. It was tuned on
            ten high school teams&apos; results from 2023 to 2026 and keeps learning from races logged here, so past races can look
            slightly better than new ones will. Predictions saved before race day don&apos;t have that advantage, so they come first
            on this page.
          </p>
        </HowItWorks>
      </div>

      {(data?.seasons.length ?? 0) > 0 && (
        <div className="track-filters">
          <select aria-label="Season" value={f.season_id} onChange={(e) => setF({ ...f, season_id: e.target.value })}>
            <option value="">All Seasons</option>
            {data!.seasons.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
          </select>
          <select aria-label="Event" value={f.event} onChange={(e) => setF({ ...f, event: e.target.value })}>
            <option value="">All Events</option>
            {EVENTS.map((e) => <option key={e} value={e}>{eventName(e)}</option>)}
          </select>
          <select aria-label="Boys or girls" value={f.sex} onChange={(e) => setF({ ...f, sex: e.target.value })}>
            <option value="">Boys and Girls</option><option value="M">Boys</option><option value="F">Girls</option>
          </select>
        </div>
      )}

      {error && <LoadError error={error} onRetry={() => setF({ ...f })} />}
      {!data ? (!error && <div className="muted">Loading…</div>) : nothing ? (
        <div className="panel">
          {filtered ? <p className="muted" style={{ margin: 0 }}>No checked races match these filters.</p> : (
            <>
              <p style={{ marginTop: 0 }}>Nothing to check yet. The record starts with an athlete&apos;s second logged race.</p>
              <Link href="/import"><button>Import Results</button></Link>
              <TenTeams />
            </>
          )}
        </div>
      ) : (
        <div className="stack" style={{ opacity: loading ? 0.55 : 1 }} aria-busy={loading}>
          <SavedAhead data={data} event={f.event} />
          <Overall data={data} event={f.event} />
          <div className="grid2 even">
            <ByEvent data={data} />
            <ByAthlete data={data} event={f.event} />
          </div>
          <TenTeams />
          {data.compare.length > 0 && <Compare rows={data.compare} />}
          <Races races={data.races} />
        </div>
      )}
    </div>
  );
}

const missOf = (x: { avg_miss: number | null; avg_miss_pct: number | null }, event: string) => (event ? secs(x.avg_miss) : pct(x.avg_miss_pct, 1));

/** The real test: predictions stored before the race was run. */
function SavedAhead({ data, event }: { data: TrackRecord; event: string }) {
  const s = data.saved_ahead;
  return (
    <div className="panel">
      <h2 style={{ marginBottom: 6 }}>Saved Before Race Day</h2>
      {s.races === 0 ? (
        <p style={{ margin: 0 }}>
          None here yet. Gressen saves its predictions every time you log a race or workout, then scores them when the next race is logged.
          {data.estimated_dates > 0 && " Races with estimated dates can’t count, because there’s no proof the prediction came first."}
        </p>
      ) : (
        <>
          <p style={{ margin: "0 0 14px" }}>The real test: these times were already saved when the athletes raced.</p>
          <div className="progress-stats">
            <div className="stat-block">
              <div className="stat-label">Races</div>
              <div className="stat-value">{s.races.toLocaleString("en-US")}</div>
              {s.races < FEW && <div className="stat-sub">Too few to judge yet</div>}
            </div>
            <div className="stat-block">
              <div className="stat-label">Average Miss</div>
              <div className="stat-value">{missOf(s, event)}</div>
              <div className="stat-sub">{event ? `${pct(s.avg_miss_pct, 1)} of the race time` : "Of the race time, faster or slower"}</div>
            </div>
            <div className="stat-block">
              <div className="stat-label">In Range</div>
              <div className="stat-value">{pct(s.in_range_pct)}</div>
              <div className="stat-sub">Ran inside the likely range. The aim is about {data.range_pct}%</div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function Overall({ data, event }: { data: TrackRecord; event: string }) {
  const o = data.overall;
  return (
    <div className="panel">
      <h2 style={{ marginBottom: 6 }}>Looking Back</h2>
      <p style={{ margin: "0 0 14px" }}>
        What today&apos;s version of Gressen would have predicted for <b>{count(o.races, "race")}</b> by <b>{count(o.athletes, "athlete")}</b>,
        from earlier results only.
      </p>
      <div className="progress-stats">
        <div className="stat-block">
          <div className="stat-label">Average Miss</div>
          <div className="stat-value">{missOf(o, event)}</div>
          <div className="stat-sub">{event ? `${pct(o.avg_miss_pct, 1)} of the race time` : "Of the race time, faster or slower"}</div>
        </div>
        <div className="stat-block">
          <div className="stat-label">In Range</div>
          <div className="stat-value">{pct(o.in_range_pct)}</div>
          <div className="stat-sub">Ran inside the likely range. The aim is about {data.range_pct}%</div>
        </div>
        <div className="stat-block">
          <div className="stat-label">Faster Than Predicted</div>
          <div className="stat-value">{pct(o.faster_pct)}</div>
          <div className="stat-sub">About half is ideal</div>
        </div>
      </div>
      {data.estimated_dates > 0 && (
        <p className="muted small" style={{ margin: "4px 0 0" }}>
          {data.estimated_dates === o.races ? "These races all have" : `${count(data.estimated_dates, "race")} ${data.estimated_dates === 1 ? "has" : "have"}`} estimated
          dates from a season import, so the order across events is a best guess.
        </p>
      )}
    </div>
  );
}

function ByEvent({ data }: { data: TrackRecord }) {
  return (
    <div className="panel">
      <h2>By Event</h2>
      <div className="table-scroll"><table className="accuracy">
        <thead><tr><th>Event</th><th className="num">Races</th><th className="num">Average Miss</th><th className="num">In Range</th></tr></thead>
        <tbody>
          {data.events.map((e) => (
            <tr key={e.event}>
              <td><b>{eventName(e.event)}</b></td>
              <td className="num">{e.races.toLocaleString("en-US")}</td>
              <td className="num nowrap"><b>{secs(e.avg_miss)}</b></td>
              <td className="num">{pct(e.in_range_pct)}</td>
            </tr>
          ))}
        </tbody>
      </table></div>
    </div>
  );
}

type Split = "last" | "grade" | "sex" | "speed";

function ByAthlete({ data, event }: { data: TrackRecord; event: string }) {
  const [split, setSplit] = useState<Split>("last");
  const rows = {
    last: data.moments.map((m) => ({ ...m, label: LAST_RACED[m.moment] })),
    grade: data.groups.grade.map((g) => ({ ...g, label: GRADES[g.group] })),
    sex: data.groups.sex.map((g) => ({ ...g, label: SEXES[g.group] })),
    speed: data.groups.speed.map((g) => ({ ...g, label: SPEEDS[g.group] })),
  };
  const tabs: [Split, string, string][] = [["last", "Last Ran It", "Last Ran It"], ["grade", "Grade", "Grade"],
    ["sex", "Boys and Girls", "Team"], ["speed", "Speed", "Predicted Time"]];
  const shown = rows[split];
  return (
    <div className="panel">
      <h2>By Athlete</h2>
      <div className="tabs">
        {tabs.map(([k, name]) => (
          <button key={k} className={split === k ? "active" : ""} aria-pressed={split === k} onClick={() => setSplit(k)}>{name}</button>
        ))}
      </div>
      {shown.length === 0 ? (
        <p className="muted small" style={{ margin: 0 }}>
          {split === "grade" ? "Add graduation years on the Roster to see this." : "Not enough races yet."}
        </p>
      ) : (
        <div className="table-scroll"><table className="accuracy">
          <thead><tr><th>{tabs.find(([k]) => k === split)![2]}</th><th className="num">Races</th><th className="num">Average Miss</th><th className="num">In Range</th></tr></thead>
          <tbody>
            {shown.map((m) => (
              <tr key={m.label}>
                <td><b>{m.label}</b></td>
                <td className="num">{m.races.toLocaleString("en-US")}</td>
                <td className="num nowrap"><b>{missOf(m, event)}</b></td>
                <td className="num">{pct(m.in_range_pct)}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
      {shown.some((m) => m.races < FEW) && <p className="muted small" style={{ margin: "8px 0 0" }}>Rows with fewer than {FEW} races can swing a lot.</p>}
    </div>
  );
}

/** Real results for comparison, closed until asked for. Never names a school. */
function TenTeams() {
  return (
    <HowItWorks title="Results From Ten High School Teams">
      <p style={{ margin: "0 0 8px" }}>
        {DATA.checked.toLocaleString("en-US")} real races from 2023 to 2026, each team scored by a version of Gressen that never saw it. Slower athletes and athletes new
        to an event are the hardest to predict, and more of them land outside the likely range.
      </p>
      <div className="table-scroll"><table className="accuracy">
        <thead><tr><th>Athletes</th><th className="num">Races</th><th className="num">Average Miss</th><th className="num">In Range</th></tr></thead>
        {BY_ATHLETE.map((g) => (
          <tbody key={g.title}>
            <tr><th colSpan={4} scope="rowgroup">{g.title}</th></tr>
            {g.rows.map((r) => (
              <tr key={r.label}>
                <td>{r.label}</td>
                <td className="num">{r.races.toLocaleString("en-US")}</td>
                <td className="num">{pct(r.missPct, 1)}</td>
                <td className="num">{pct(r.inRangePct)}</td>
              </tr>
            ))}
          </tbody>
        ))}
      </table></div>
    </HowItWorks>
  );
}

function Compare({ rows }: { rows: TrackCompare[] }) {
  const better = (mine: number, other: number, text: string) => (mine < other ? <b>{text}</b> : text);
  return (
    <div className="panel">
      <h2 style={{ marginBottom: 2 }}>Gressen vs. Other Predictions</h2>
      <p className="muted small" style={{ margin: "0 0 8px" }}>Average miss for each, on the same races. The closer one is in bold.</p>
      <div className="table-scroll"><table className="accuracy">
        <thead><tr>
          <th>Event</th><th>Compared With</th><th className="num">Their Miss</th><th className="num">Gressen&apos;s Miss</th>
          <th className="num hide-mobile">Gressen Was Closer</th>
        </tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={`${r.event}-${r.source}`}>
              <td>{i === 0 || rows[i - 1].event !== r.event ? <b>{eventName(r.event)}</b> : ""}</td>
              <td>{r.label}<div className="muted small show-mobile">Gressen closer: <span className="nowrap">{r.app_closer} of {r.races}</span></div></td>
              <td className="num nowrap">{better(r.other_miss, r.app_miss, secs(r.other_miss))}</td>
              <td className="num nowrap">{better(r.app_miss, r.other_miss, secs(r.app_miss))}</td>
              <td className="num nowrap hide-mobile">{r.app_closer} of {count(r.races, "race")}</td>
            </tr>
          ))}
        </tbody>
      </table></div>
      <HowItWorks>
        Past Year&apos;s Best assumes the athlete will match their fastest time in the event from the past year. Race Results
        Alone is Gressen without your workouts, on the races where they changed the prediction. How much workouts count is still an estimate, so this
        shows whether logging them is helping. Your{" "}
        <Link href="/formulas">formulas</Link> and the times you lock in on an athlete&apos;s page or a meet are added here once
        they have races to score. A race where both were equally close isn&apos;t counted as closer for Gressen.
      </HowItWorks>
    </div>
  );
}

const SHOWN = 8;

function Races({ races }: { races: TrackRecord["races"] }) {
  const [tab, setTab] = useState<"latest" | "biggest" | "saved">("latest");
  const [all, setAll] = useState(false);
  const from = tab === "saved" && races.saved.length === 0 ? "latest" : tab;  // a filter can empty the saved list
  const list = all ? races[from] : races[from].slice(0, SHOWN);
  return (
    <div className="panel">
      <h2>Individual Races</h2>
      <div className="tabs">
        <button className={from === "latest" ? "active" : ""} aria-pressed={from === "latest"} onClick={() => setTab("latest")}>Latest</button>
        <button className={tab === "biggest" ? "active" : ""} aria-pressed={tab === "biggest"} onClick={() => setTab("biggest")}>Biggest Misses</button>
        {races.saved.length > 0 && (
          <button className={tab === "saved" ? "active" : ""} aria-pressed={tab === "saved"} onClick={() => setTab("saved")}>Saved Before Race Day</button>
        )}
      </div>
      <div className="table-scroll"><table className="accuracy">
        <thead><tr>
          <th>Athlete</th><th className="hide-mobile">Event</th><th className="hide-mobile">Date</th><th className="num">Predicted</th>
          <th className="num hide-mobile">Likely Range</th><th className="num">Ran</th><th className="num">Difference</th>
        </tr></thead>
        <tbody>
          {list.map((r) => {
            const day = `${shortDate(r.date)}${r.estimated ? " est." : ""}`;
            return (
              <tr key={r.id}>
                <td className="lead"><Link prefetch={false} href={`/athletes/${r.athlete_id}`}>{r.name}</Link><div className="muted small show-mobile">{eventName(r.event)} · {day}</div></td>
                <td className="hide-mobile">{eventName(r.event)}</td>
                <td className="nowrap hide-mobile">{day}</td>
                <td className="num">{fmtTime(r.predicted)}</td>
                <td className="num nowrap muted hide-mobile">{fmtTime(r.range_low)} – {fmtTime(r.range_high)}</td>
                <td className="num"><b className={windClass(r.wind)}>{fmtTime(r.actual)}</b></td>
                <td className="num nowrap"><span className={r.error < 0 ? "good-text" : "muted"}>{r.error === 0 ? "Exact" : timeDiff(r.error)}</span></td>
              </tr>
            );
          })}
        </tbody>
      </table></div>
      {races[from].length > SHOWN && (
        <button type="button" className="link small see-all" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? "Show Fewer" : `Show ${races[from].length}`}
        </button>
      )}
    </div>
  );
}

export default function Page() {
  return <Shell><TrackRecordPage /></Shell>;
}
