"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { HowItWorks } from "@/components/HowItWorks";
import Shell, { useMe } from "@/components/Shell";
import { api, TrackCompare, TrackRace, TrackRecord } from "@/lib/api";
import { eventName, fmtTime, shortDate, windClass } from "@/lib/format";

const EVENTS = ["100m", "200m", "400m", "800m", "1600m"];
const MOMENTS = {
  later: ["Later in the Season", "Raced the event earlier this season"],
  opener: ["First Race of the Season", "Last raced it in an earlier season"],
  new: ["New to the Event", "Predicted from other events"],
} as const;

const count = (n: number, word: string) => `${n.toLocaleString("en-US")} ${word}${n === 1 ? "" : "s"}`;
const secs = (n: number | null) => (n === null ? "–" : `${n.toFixed(2)} s`);
const pct = (n: number | null, places = 0) => (n === null ? "–" : `${n.toFixed(places)}%`);
/** Which way results fell, on average: "0.12 s slower" than predicted. */
const lean = (n: number | null) => (n === null ? "–" : Math.abs(n) < 0.005 ? "Even" : `${Math.abs(n).toFixed(2)} s ${n < 0 ? "faster" : "slower"}`);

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
      <div>
        <h1>Track Record</h1>
        <p className="muted small" style={{ margin: 0 }}>How close the app&apos;s predictions have come to your athletes&apos; real results.</p>
        {demo && (
          <p className="warnbox" style={{ margin: "10px 0 0" }}>
            These are the app&apos;s real predictions checked against made-up races, to show how the page works. For how close it has
            come to real high school results, see <Link href="/welcome#accuracy">the front page</Link>.
          </p>
        )}
        <HowItWorks>
          <p style={{ margin: "0 0 8px" }}>
            Every logged race in the 100m, 200m, 400m, 800m and 1600m is checked against the app&apos;s Current Fitness prediction going
            into that day, using only what was logged for earlier days. Graduated athletes count too. Races with nothing earlier to
            predict them from aren&apos;t checked{data && data.not_predicted > 0 ? ` (${data.not_predicted.toLocaleString("en-US")} here)` : ""}. Hand times get the usual sprint conversion.
          </p>
          <p style={{ margin: "0 0 8px" }}>
            Past races are checked by today&apos;s version of the app looking back. Its 800m and 1600m predictions were tuned on ten high
            school teams&apos; results from 2023 to 2026. If your team was one of them, those seasons can look slightly better than new
            ones will. Predictions saved before the race, counted on their own, don&apos;t have that advantage.
          </p>
          <p style={{ margin: 0 }}>
            Average miss is how far the result was from the prediction, either way. With events mixed it&apos;s shown as a
            percentage of the race time, since two seconds means much more in a 200m than in a 1600m.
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

      {error && <div className="err">{error}</div>}
      {!data ? (!error && <div className="muted">Loading…</div>) : nothing ? (
        <div className="panel">
          {filtered ? <p className="muted" style={{ margin: 0 }}>No checked races match these filters.</p> : (
            <>
              <p style={{ marginTop: 0 }}>Nothing to check yet. The record starts with an athlete&apos;s second logged race.</p>
              <Link href="/import"><button>Import Results</button></Link>
            </>
          )}
        </div>
      ) : (
        <div className="stack" style={{ opacity: loading ? 0.55 : 1 }} aria-busy={loading}>
          <Overall data={data} event={f.event} />
          <div className="grid2 even">
            <ByEvent data={data} />
            <Moments data={data} event={f.event} />
          </div>
          {data.compare.length > 0 && <Compare rows={data.compare} />}
          <Races races={data.races} />
        </div>
      )}
    </div>
  );
}

function Overall({ data, event }: { data: TrackRecord; event: string }) {
  const o = data.overall, s = data.saved_ahead;
  const miss = (x: { avg_miss: number | null; avg_miss_pct: number | null }) => (event ? secs(x.avg_miss) : pct(x.avg_miss_pct, 1));
  return (
    <div className="panel">
      <div className="progress-stats meet-stats">
        <div className="stat-block">
          <div className="stat-label">Races Checked</div>
          <div className="stat-value">{o.races.toLocaleString("en-US")}</div>
          <div className="stat-sub">{count(o.athletes, "athlete")}</div>
        </div>
        <div className="stat-block">
          <div className="stat-label">Average Miss</div>
          <div className="stat-value">{miss(o)}</div>
          <div className="stat-sub">{event ? `${pct(o.avg_miss_pct, 1)} of the race time` : "Of the race time"}</div>
        </div>
        <div className="stat-block">
          <div className="stat-label">In Range</div>
          <div className="stat-value">{pct(o.in_range_pct)}</div>
          <div className="stat-sub">Built to hold {data.range_pct}%</div>
        </div>
        <div className="stat-block">
          <div className="stat-label">Beat the Prediction</div>
          <div className="stat-value">{pct(o.faster_pct)}</div>
          <div className="stat-sub">Near 50% means no lean</div>
        </div>
      </div>
      <p className="small" style={{ margin: "12px 0 0" }}>
        <b>Saved Before the Race:</b>{" "}
        {s.races > 0
          ? <>{count(s.races, "race")}, with an average miss of {miss(s)} and {pct(s.in_range_pct)} in range.</>
          : <span className="muted">None yet. Races you log from here on are also scored against what the app had saved before race day.</span>}
      </p>
      {data.estimated_dates > 0 && (
        <p className="muted small" style={{ margin: "4px 0 0" }}>
          {data.estimated_dates === o.races ? "These races all have" : `${count(data.estimated_dates, "race")} ${data.estimated_dates === 1 ? "has" : "have"}`} estimated
          dates from a season import. The order within an event is right, but the order across events is a best guess.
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
        <thead><tr><th>Event</th><th className="num">Races</th><th className="num">Average Miss</th><th className="num">In Range</th><th className="num hide-mobile">Athletes Ran</th></tr></thead>
        <tbody>
          {data.events.map((e) => (
            <tr key={e.event}>
              <td><b>{eventName(e.event)}</b></td>
              <td className="num">{e.races.toLocaleString("en-US")}</td>
              <td className="num nowrap"><b>{secs(e.avg_miss)}</b> <span className="muted small">{pct(e.avg_miss_pct, 1)}</span></td>
              <td className="num">{pct(e.in_range_pct)}</td>
              <td className="num nowrap hide-mobile">{lean(e.lean)}</td>
            </tr>
          ))}
        </tbody>
      </table></div>
    </div>
  );
}

function Moments({ data, event }: { data: TrackRecord; event: string }) {
  return (
    <div className="panel">
      <h2>What the App Had to Go On</h2>
      <div className="table-scroll"><table className="accuracy">
        <thead><tr><th>Race</th><th className="num">Races</th><th className="num">Average Miss</th><th className="num">In Range</th></tr></thead>
        <tbody>
          {data.moments.map((m) => (
            <tr key={m.moment}>
              <td><b>{MOMENTS[m.moment][0]}</b><div className="muted small">{MOMENTS[m.moment][1]}</div></td>
              <td className="num">{m.races.toLocaleString("en-US")}</td>
              <td className="num nowrap"><b>{event ? secs(m.avg_miss) : pct(m.avg_miss_pct, 1)}</b></td>
              <td className="num">{pct(m.in_range_pct)}</td>
            </tr>
          ))}
        </tbody>
      </table></div>
    </div>
  );
}

function Compare({ rows }: { rows: TrackCompare[] }) {
  const better = (mine: number, other: number, text: string) => (mine < other ? <b>{text}</b> : text);
  return (
    <div className="panel">
      <h2 style={{ marginBottom: 2 }}>The App Next to Other Ways of Predicting</h2>
      <p className="muted small" style={{ margin: "0 0 8px" }}>Same races on both sides. The smaller average miss is in bold.</p>
      <div className="table-scroll"><table className="accuracy">
        <thead><tr>
          <th>Event</th><th>Compared With</th><th className="num hide-mobile">Races</th><th className="num">App Miss</th>
          <th className="num">Other Miss</th><th className="num hide-mobile">App Closer</th><th className="num hide-mobile">Other Closer</th>
        </tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={`${r.event}-${r.source}`}>
              <td>{i === 0 || rows[i - 1].event !== r.event ? <b>{eventName(r.event)}</b> : ""}</td>
              <td>{r.label}<div className="muted small show-mobile">{count(r.races, "race")}</div></td>
              <td className="num hide-mobile">{r.races}</td>
              <td className="num nowrap">{better(r.app_miss, r.other_miss, secs(r.app_miss))}</td>
              <td className="num nowrap">{better(r.other_miss, r.app_miss, secs(r.other_miss))}</td>
              <td className="num hide-mobile">{r.app_closer}</td>
              <td className="num hide-mobile">{r.other_closer}</td>
            </tr>
          ))}
        </tbody>
      </table></div>
      <HowItWorks>
        Repeating Their Best guesses that the athlete will match their best time in the event from the past year. Your{" "}
        <Link href="/formulas">formulas</Link> and the times you lock in on an athlete&apos;s page or a meet are added here once
        they have races to score. Closer counts leave out ties.
      </HowItWorks>
    </div>
  );
}

const SHOWN = 8;

function Races({ races }: { races: TrackRecord["races"] }) {
  const [tab, setTab] = useState<"latest" | "biggest">("latest");
  const [all, setAll] = useState(false);
  const list = all ? races[tab] : races[tab].slice(0, SHOWN);
  const diff = (r: TrackRace) => `${r.error > 0 ? "+" : r.error < 0 ? "−" : ""}${fmtTime(Math.abs(r.error))}`;
  return (
    <div className="panel">
      <h2>Race by Race</h2>
      <div className="tabs">
        <button className={tab === "latest" ? "active" : ""} aria-pressed={tab === "latest"} onClick={() => setTab("latest")}>Latest</button>
        <button className={tab === "biggest" ? "active" : ""} aria-pressed={tab === "biggest"} onClick={() => setTab("biggest")}>Biggest Misses</button>
      </div>
      <div className="table-scroll"><table className="accuracy">
        <thead><tr>
          <th>Athlete</th><th className="hide-mobile">Event</th><th className="hide-mobile">Date</th><th className="num">Predicted</th>
          <th className="num hide-mobile">Range</th><th className="num">Ran</th><th className="num">Miss</th><th className="num wide-only">In Range</th>
        </tr></thead>
        <tbody>
          {list.map((r) => {
            const day = `${shortDate(r.date)}${r.estimated ? " est." : ""}`;
            return (
              <tr key={r.id}>
                <td><Link href={`/athletes/${r.athlete_id}`}>{r.name}</Link><div className="muted small show-mobile">{eventName(r.event)} · {day}</div></td>
                <td className="hide-mobile">{eventName(r.event)}</td>
                <td className="nowrap hide-mobile">{day}</td>
                <td className="num">{fmtTime(r.predicted)}</td>
                <td className="num nowrap muted hide-mobile">{fmtTime(r.range_low)} – {fmtTime(r.range_high)}</td>
                <td className="num"><b className={windClass(r.wind)}>{fmtTime(r.actual)}</b></td>
                <td className="num nowrap"><span className={r.error < 0 ? "good-text" : "muted"}>{diff(r)}</span></td>
                <td className="num wide-only">{r.in_range ? "Yes" : <span className="muted">No</span>}</td>
              </tr>
            );
          })}
        </tbody>
      </table></div>
      {races[tab].length > SHOWN && (
        <button type="button" className="link small see-all" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? "Show Fewer" : `Show ${races[tab].length}`}
        </button>
      )}
      <p className="muted small" style={{ margin: "8px 0 0" }}>Miss is the result minus the prediction, so a minus means faster than predicted.</p>
    </div>
  );
}

export default function Page() {
  return <Shell><TrackRecordPage /></Shell>;
}
