"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { HowItWorks } from "@/components/HowItWorks";
import CalendarNotice from "@/components/CalendarNotice";
import FoundingNotice from "@/components/FoundingNotice";
import Shell from "@/components/Shell";
import { TeamGraph } from "@/components/TeamGraph";
import { TeamHero } from "@/components/TeamHero";
import { TrendPct } from "@/components/Trend";
import { api, GroupSummary, Meta, Standard, StandardView, TeamHome, TrendName, TrendRow } from "@/lib/api";
import { eventName, fmtTime, longDate, parseTime, sexLabel, shortDate, timeDiff, windClass } from "@/lib/format";

const TRENDS: { key: TrendName; title: string }[] = [
  { key: "improving", title: "Improving" }, { key: "flat", title: "Flat" }, { key: "declining", title: "Declining" },
];

function Home() {
  const [data, setData] = useState<TeamHome | null>(null);
  const [error, setError] = useState("");
  const [group, setGroup] = useState(""); // the lists below narrow to this event group
  const [trend, setTrend] = useState<TrendName>("improving"); // phones only: the one list showing of the three
  const load = () => api<TeamHome>("/team/home").then(setData).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  if (error) return <LoadError error={error} />;
  if (!data) return <div className="muted">Loading…</div>;
  const d = data.definitions;
  const empty = data.stats.athletes === 0;
  const inGroup = (r: { groups: string[] }) => !group || r.groups.includes(group);
  const improving = data.improving.filter(inGroup), flat = data.flat.filter(inGroup);
  const declining = (data.declining ?? []).filter(inGroup);
  const closest = data.closest_pr.filter(inGroup), newPrs = data.recent_prs.filter(inGroup);
  const only = group && <span className="small only"> {group} Only</span>;
  const who = group ? `Nobody in ${group}` : "Nobody";

  return (
    <div className="stack">
      <TeamHero team={data.team} stats={data.stats} seasonLabel={data.season.label} meet={!empty && <NextMeet meet={data.next_meet} />}
        statsHead={(
          <div className="row between" style={{ flexWrap: "nowrap" }}>
            <div>
              <h2 style={{ margin: 0 }}>{data.season.label}</h2>
              {data.season_note && <div className="muted small">{data.season_note}</div>}
            </div>
            <Link href="/roster" className="hide-mobile"><button className="secondary">Open Roster</button></Link>
          </div>
        )}
        onChange={(team) => setData({ ...data, team })}>
        <TeamGraph improving={data.improving} flat={data.flat} declining={data.declining ?? []} />
      </TeamHero>

      <FoundingNotice />
      <CalendarNotice />

      {empty ? (
        <div className="panel">
          <p style={{ marginTop: 0 }}>No athletes yet. Add your roster to see who&apos;s improving, flat or declining and who&apos;s closest to a PR.</p>
          <div className="row">
            <Link href="/import"><button>Import</button></Link>
            <Link href="/roster"><button className="secondary">Add by Hand</button></Link>
          </div>
        </div>
      ) : (
        <>
          {(data.groups.length > 0 || data.few_races > 0) && <Groups groups={data.groups} ungrouped={data.ungrouped} fewRaces={data.few_races} picked={group} onPick={setGroup} />}
          <div className="home-grid" key={group}>
            <section className="panel trends">
            <h2 style={{ margin: 0 }}>Trends{only}</h2>
            <div className="tabs trend-tabs show-mobile">
              {TRENDS.map((t) => (
                <button type="button" key={t.key} className={`${t.key}${trend === t.key ? " active" : ""}`} aria-pressed={trend === t.key} onClick={() => setTrend(t.key)}>
                  {t.title} {{ improving, flat, declining }[t.key].length}
                </button>
              ))}
            </div>
            <div className="trend-grid">
            <Card title="Improving" trend="improving" off={trend !== "improving"} count={improving.length}
              hint={`Season best at least ${d.improving_pct}% faster than before the season, in their main event.`}
              empty={`${who} is ahead of their pre-season best yet.`}>
              {improving.map((r) => <TrendItem key={r.athlete_id} r={r} />)}
            </Card>
            <Card title="Flat" trend="flat" off={trend !== "flat"} count={flat.length}
              hint={`${d.flat_races}+ races in their main event, and within ${d.improving_pct}% of their best before the season.`}
              empty={`${who} looks flat right now.`}>
              {flat.map((r) => <TrendItem key={r.athlete_id} r={r} />)}
            </Card>
            <Card title="Declining" trend="declining" off={trend !== "declining"} count={declining.length}
              hint={`${d.flat_races}+ races in their main event, and at least ${d.improving_pct}% slower than before the season.`}
              empty={`${who} is behind their pre-season best.`}>
              {declining.map((r) => <TrendItem key={r.athlete_id} r={r} />)}
            </Card>
            </div>
            </section>
            <Card title="Closest to a PR" only={only} count={closest.length}
              hint={`Predicted time within ${d.pr_window_pct}% of their all-time best.`}
              how="PR Likely means the predicted time beats the PR by more than Gressen's usual miss. PR Possible means it beats the PR by less than that. Otherwise the gap to the PR is shown."
              empty={`${who} has a predicted time near their PR yet.`}>
              {closest.map((r) => (
                <li key={r.athlete_id}>
                  <Link prefetch={false} href={`/athletes/${r.athlete_id}`} className="home-item">
                    <div className="home-item-main">
                      <b>{r.name}</b>
                      <span className="muted small">{r.event_name} · PR {fmtTime(r.pr)} · Predicted {fmtTime(r.predicted)}</span>
                    </div>
                    {r.chance === "likely" ? <span className="badge pr">PR Likely</span>
                      : r.chance === "possible" ? <span className="badge grey">PR Possible</span>
                      : <span className="delta">{fmtTime(Math.abs(r.gap))} Away</span>}
                  </Link>
                </li>
              ))}
            </Card>
            <Card title="New PRs" only={only} count={newPrs.length}
              hint={`Races that beat the athlete's earlier best, in the last ${d.recent_pr_days} days of team racing.`}
              empty={`No new PRs${group ? ` in ${group}` : ""} in the last month of racing.`}>
              {newPrs.map((r, i) => (
                <li key={`${r.athlete_id}-${r.event}-${i}`}>
                  <Link prefetch={false} href={`/athletes/${r.athlete_id}`} className="home-item">
                    <div className="home-item-main">
                      <b>{r.name}</b>
                      <span className="muted small">{r.event_name} · {shortDate(r.date)}{r.meet ? ` · ${r.meet}` : ""}</span>
                    </div>
                    <div className="home-item-side">
                      <b className={windClass(r.wind)}>{fmtTime(r.mark)}</b>
                      <span className="delta good">{timeDiff(-r.improvement)}</span>
                    </div>
                  </Link>
                </li>
              ))}
            </Card>
          </div>
          <Standards views={data.standards} windowPct={d.standard_window_pct} onChange={load} />
        </>
      )}
    </div>
  );
}

/** How each event group is doing as a whole. Picking one narrows the lists below to it. */
function Groups({ groups, ungrouped, fewRaces, picked, onPick }: {
  groups: GroupSummary[]; ungrouped: number; fewRaces: number; picked: string; onPick: (group: string) => void;
}) {
  return (
    <section className="panel">
      <div className="row between">
        <div>
          <h2 style={{ margin: 0 }}>Event Groups</h2>
          <div className="muted small"><span className="hide-mobile">Pick a group to see only its athletes in the lists below.</span><span className="show-mobile-inline">Tap a group for its details and its athletes below.</span></div>
        </div>
        {picked && (
          <div className="row hide-mobile">
            <Link href={`/roster?group=${encodeURIComponent(picked)}`}><button className="secondary">{picked} Roster</button></Link>
            <button type="button" className="secondary" onClick={() => onPick("")}>Show All</button>
          </div>
        )}
      </div>
      <div className="group-grid">
        {groups.map((g) => (
          <button type="button" key={g.name} className="group-tile" aria-pressed={picked === g.name}
            onClick={() => onPick(picked === g.name ? "" : g.name)}>
            <span className="row between" style={{ flexWrap: "nowrap" }}>
              <b className="part">{g.name}</b>
              {picked !== g.name && <span className="show-mobile-inline small nowrap group-line"><b className="good-text">{g.improving}</b> of {g.athletes} Improving</span>}
              <span className={`muted small nowrap${picked === g.name ? "" : " hide-mobile"}`}>{g.athletes} {g.athletes === 1 ? "Athlete" : "Athletes"}</span>
              <span className="chevron show-mobile-inline" aria-hidden />
            </span>
            <span className="group-stats">
              <span><b className="good-text">{g.improving}</b> Improving</span>
              <span><b className="warn-text">{g.flat}</b> Flat</span>
              <span><b className="bad-text">{g.declining}</b> Declining</span>
              <span><b>{g.recent_prs}</b> New {g.recent_prs === 1 ? "PR" : "PRs"}</span>
            </span>
            <span className="group-gap">
              <span className="muted small">Most Often Furthest Behind</span>
              {g.gap ? (
                <span className="small"><b>{g.gap.labels.join(", ")}</b> <span className="muted">
                  {g.gap.athletes}{g.gap.labels.length > 1 ? " each" : ""} of {g.compared}</span></span>
              ) : <span className="small muted">{g.compared ? "No shared area" : "Not enough events yet"}</span>}
            </span>
          </button>
        ))}
      </div>
      {picked && (
        <div className="row show-mobile group-picked">
          <Link href={`/roster?group=${encodeURIComponent(picked)}`}><button className="secondary">{picked} Roster</button></Link>
          <button type="button" className="secondary" onClick={() => onPick("")}>Show All</button>
        </div>
      )}
      {fewRaces > 0 && (
        <p className="muted small" style={{ margin: "10px 0 0" }}>
          {fewRaces} {fewRaces === 1 ? "athlete" : "athletes"} with fewer than two races in their last year of racing {fewRaces === 1 ? "isn't" : "aren't"} counted here.
        </p>
      )}
      {ungrouped > 0 && (
        <p className="muted small" style={{ margin: "10px 0 0" }}>
          {ungrouped} {ungrouped === 1 ? "athlete isn't" : "athletes aren't"} in one of these groups yet. Log a race, or pick a group under Edit Athlete.
        </p>
      )}
      <HowItWorks>
        Athletes are grouped by the races they ran most in their last year of racing, unless a coach picked a group under
        Edit Athlete. The 1600 counts as Mid Distance for athletes who race the 800 more, and as Distance for those who
        race the 3200 more. Anyone with two groups counts in both. Athletes with fewer than two
        races in that year are left out of these counts until they race again, but they stay on the roster. Most Often Furthest Behind is the area at least three
        athletes in the group are furthest behind in, next to their own other events, out of those
        with enough events to compare. It compares today&apos;s marks and
        doesn&apos;t forecast improvement.
      </HowItWorks>
    </section>
  );
}

const LIST_SHOWN = 5;

/** The first few rows, with the rest one tap away. */
function SeeAll({ items, noun = "" }: { items: React.ReactNode[]; noun?: string }) {
  const [all, setAll] = useState(false);
  return (
    <>
      <ul className="home-list">{all ? items : items.slice(0, LIST_SHOWN)}</ul>
      {items.length > LIST_SHOWN && (
        <button type="button" className="link small see-all" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? "Show Fewer" : `See All ${items.length}${noun}`}
        </button>
      )}
    </>
  );
}

function NextMeet({ meet }: { meet: TeamHome["next_meet"] }) {
  if (!meet) {
    return (
      <>
        <div><div className="muted">Next Meet</div><h2>No Upcoming Meets</h2></div>
        <Link href="/meets"><button>Add a Meet</button></Link>
      </>
    );
  }
  const when = meet.days === 0 ? "Today" : meet.days === 1 ? "Tomorrow" : `In ${meet.days} Days`;
  return (
    <>
      <div style={{ minWidth: 0 }}>
        <div className="muted">Next Meet · {when}</div>
        <h2>{meet.name}{meet.championship && <span className="badge" style={{ marginLeft: 8 }}>Championship</span>}</h2>
        <div className="muted">
          {longDate(meet.date)} · {meet.venue === "indoor" ? "Indoor" : "Outdoor"} · {meet.entries} {meet.entries === 1 ? "Entry" : "Entries"} · {meet.relays} {meet.relays === 1 ? "Relay" : "Relays"}
        </div>
      </div>
      <Link prefetch={false} href={`/meets/${meet.id}`}><button>{meet.entries || meet.relays ? "Open Meet" : "Plan Entries"}</button></Link>
    </>
  );
}

function Card({ title, only, count, hint, how, empty, trend, off, children }: {
  title: string; only?: React.ReactNode; count: number; hint: string; how?: string; empty: string; trend?: TrendName;
  /** Phones: another tab is showing. */
  off?: boolean; children: React.ReactNode;
}) {
  const items = Array.isArray(children) ? children : [children];
  return (
    <section className={`panel${trend ? ` trend-card ${trend}` : ""}${off ? " off" : ""}`}>
      <div className="row between card-head" style={{ flexWrap: "nowrap" }}>
        {trend ? <h3 className="part" style={{ margin: 0 }}>{title}</h3> : <h2 style={{ margin: 0 }}>{title}{only}</h2>}
        <span className="card-count">{count}</span>
      </div>
      <p className="muted small" style={{ margin: "4px 0 8px" }}>{hint}</p>
      {items.length === 0 ? <p className="muted small">{empty}</p> : <SeeAll items={items} />}
      {how && <HowItWorks>{how}</HowItWorks>}
    </section>
  );
}

function TrendItem({ r }: { r: TrendRow }) {
  return (
    <li>
      <Link prefetch={false} href={`/athletes/${r.athlete_id}`} className="home-item">
        <div className="home-item-main">
          <b>{r.name}</b>
          <span className="item-time">{r.event_name} SB <b>{fmtTime(r.season_best)}</b></span>
          <span className="muted small">{r.baseline_label} {fmtTime(r.baseline)}</span>
          {r.note && <span className="muted small">{r.note}</span>}
        </div>
        <TrendPct r={r} />
      </Link>
    </li>
  );
}

// ---- standards ---------------------------------------------------------------

function Standards({ views, windowPct, onChange }: { views: StandardView[]; windowPct: number; onChange: () => void }) {
  const [adding, setAdding] = useState(false);
  const [allMet, setAllMet] = useState<Set<number>>(new Set());
  const [open, setOpen] = useState<Set<number>>(new Set()); // phones: each mark is one line until it's tapped
  const flip = (id: number) => (prev: Set<number>) => {
    const next = new Set(prev);
    if (!next.delete(id)) next.add(id);
    return next;
  };
  const [events, setEvents] = useState<{ code: string; name: string }[]>([]);
  const [f, setF] = useState({ name: "", event: "400m", sex: "", mark: "" });
  const [error, setError] = useState("");
  useEffect(() => { api<Meta>("/meta").then((m) => setEvents(m.events)).catch(() => {}); }, []);

  async function add(e: React.FormEvent) {
    e.preventDefault(); setError("");
    const mark = parseTime(f.mark);
    if (mark === null) { setError("Enter the mark as a time, like 52.00 or 2:02.50."); return; }
    try {
      await api<Standard>("/team/standards", { method: "POST", json: { ...f, sex: f.sex || null, mark } });
      setF({ ...f, name: "", mark: "" });
      setAdding(false);
      onChange();
    } catch (err) { setError((err as Error).message); }
  }
  async function remove(s: StandardView) {
    if (!window.confirm(`Remove ${s.name} (${s.event_name})?`)) return;
    await api(`/team/standards/${s.id}`, { method: "DELETE" });
    onChange();
  }

  return (
    <section className="panel">
      <div className="row between">
        <div>
          <h2 style={{ margin: 0 }}>Qualifying Marks</h2>
          <div className="muted small">
            Your league, district or state standards and team goals. Close means a predicted time (or season best) within {windowPct}%.
          </div>
        </div>
        <button className={adding ? "secondary" : undefined} onClick={() => setAdding(!adding)}>{adding ? "Cancel" : "Add Mark"}</button>
      </div>
      {adding && (
        <form className="form" onSubmit={add} style={{ marginTop: 14 }}>
          <label className="wide">Name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="District Qualifier" required maxLength={80} /></label>
          <label>Event
            <select value={f.event} onChange={(e) => setF({ ...f, event: e.target.value })}>
              {events.map((ev) => <option key={ev.code} value={ev.code}>{eventName(ev.code)}</option>)}
            </select>
          </label>
          <label>Boys / Girls
            <select value={f.sex} onChange={(e) => setF({ ...f, sex: e.target.value })}>
              <option value="">Both</option><option value="M">Boys</option><option value="F">Girls</option>
            </select>
          </label>
          <label>Mark<input value={f.mark} onChange={(e) => setF({ ...f, mark: e.target.value })} placeholder="52.00" required inputMode="decimal" /></label>
          <button>Save</button>
        </form>
      )}
      {error && <p className="err">{error}</p>}
      {views.length === 0 && !adding && (
        <p className="muted small" style={{ marginBottom: 0 }}>No qualifying marks yet. Add one to see who has hit it and who is closest.</p>
      )}
      <div className="standards">
        {views.map((s) => (
          <div key={s.id} className="standard">
            <button type="button" className="collapse-head show-mobile" aria-expanded={open.has(s.id)} onClick={() => setOpen(flip(s.id))}>
              <span className="home-item-main">
                <b className="part">{s.name}</b>
                <span className="muted small">{s.sex ? `${sexLabel(s.sex)} ` : ""}{s.event_name} · {fmtTime(s.mark)}</span>
              </span>
              <span className="small nowrap"><b className={s.met.length ? "good-text" : undefined}>{s.met.length} Hit</b> · {s.close.length} Close</span>
              <span className="chevron" aria-hidden />
            </button>
            <div className="row between hide-mobile" style={{ flexWrap: "nowrap" }}>
              <div>
                <b className="part">{s.name}</b>
                <div className="muted small">{s.sex ? `${sexLabel(s.sex)} ` : ""}{s.event_name} · {fmtTime(s.mark)}</div>
              </div>
              <button className="ghost small" onClick={() => remove(s)} aria-label={`Remove ${s.name}`}>Remove</button>
            </div>
            <div className={open.has(s.id) ? undefined : "hide-mobile"}>
            {s.met.length > 0 && (
              <div className="chips">
                {(allMet.has(s.id) ? s.met : s.met.slice(0, LIST_SHOWN)).map((m) => (
                  <Link key={m.athlete_id} prefetch={false} href={`/athletes/${m.athlete_id}`} className="chip met" title="Season Best">
                    ✓ {m.name} {fmtTime(m.season_best)}
                  </Link>
                ))}
                {s.met.length > LIST_SHOWN && (
                  <button type="button" className="link small" onClick={() => setAllMet(flip(s.id))}>
                    {allMet.has(s.id) ? "Show Fewer" : `See All ${s.met.length} Who Hit It`}
                  </button>
                )}
              </div>
            )}
            {s.close.length > 0 ? (
              <SeeAll noun=" Close" items={s.close.map((c) => (
                  <li key={c.athlete_id}>
                    <Link prefetch={false} href={`/athletes/${c.athlete_id}`} className="home-item">
                      <div className="home-item-main">
                        <b>{c.name}</b>
                        <span className="muted small">
                          {[c.predicted !== null && `Predicted ${fmtTime(c.predicted)}`, c.season_best !== null && `SB ${fmtTime(c.season_best)}`].filter(Boolean).join(" · ")}
                        </span>
                      </div>
                      <span className={`delta ${c.gap <= 0 ? "good" : ""}`}>{c.gap <= 0 ? "On Pace" : `${fmtTime(c.gap)} Away`}</span>
                    </Link>
                  </li>
                ))} />
            ) : s.met.length === 0 && <p className="muted small" style={{ margin: "8px 0 0" }}>Nobody within {windowPct}% yet.</p>}
            <button type="button" className="link small show-mobile" onClick={() => remove(s)}>Remove This Mark</button>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

export default function HomePage() {
  return <Shell><Home /></Shell>;
}
