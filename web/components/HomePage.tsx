"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { HowItWorks } from "@/components/HowItWorks";
import CalendarNotice from "@/components/CalendarNotice";
import FoundingNotice from "@/components/FoundingNotice";
import Shell from "@/components/Shell";
import { OwnTeamNote } from "@/components/Demo";
import { TeamGraph } from "@/components/TeamGraph";
import { TeamHero } from "@/components/TeamHero";
import { LIST_SHOWN, SeeAll } from "@/components/SeeAll";
import { PrItem, ThisWeek, TrendItem } from "@/components/ThisWeek";
import { TRENDS_START } from "@/components/Trend";
import { api, GroupSummary, Meta, NeedsRaces, Standard, StandardView, TeamHome, TrendName } from "@/lib/api";
import { Est } from "@/components/EstDate";
import { eventName, fmtTime, longDate, parseTime, progressLink, sexLabel, shortDate } from "@/lib/format";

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
  const declining = (data.declining).filter(inGroup);
  const anyTrend = improving.length + flat.length + declining.length > 0;
  const closest = data.closest_pr.filter(inGroup), likely = closest.filter((r) => r.chance === "likely").length, possible = closest.length - likely;
  const newPrs = data.recent_prs.filter(inGroup);
  const only = group && <span className="small only"> {group} Only</span>;
  // This Week has the whole team's new PRs, so the list below is for one group, or for when the team isn't racing.
  const prCard = !data.this_week || !!group;
  const needRaces = data.need_races.filter(inGroup);
  const needCard = data.need_races.length > 0;
  const who = group ? `Nobody in ${group}` : "Nobody";

  return (
    <div className="stack">
      <OwnTeamNote />
      <TeamHero team={data.team} stats={data.stats} seasonLabel={data.season.label} top={!empty && <ThisWeek data={data} />} meet={!empty && <NextMeet meet={data.next_meet} />}
        statsHead={(
          <div className="row between" style={{ flexWrap: "nowrap" }}>
            <div>
              <h2 style={{ margin: 0 }}>{data.season.label}</h2>
              {data.season_note && <div className="muted small">{data.season_note}</div>}
            </div>
            <Link href="/roster" className="hide-mobile"><button className="secondary">Open Roster</button></Link>
          </div>
        )}
        onChange={(team) => setData({ ...data, team })} />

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
            <p className="muted small" style={{ margin: "4px 0 0" }}>How each athlete&apos;s recent races compare with their best earlier this season.</p>
            {anyTrend ? <>
            <div className="tabs trend-tabs show-mobile">
              {TRENDS.map((t) => (
                <button type="button" key={t.key} className={`${t.key}${trend === t.key ? " active" : ""}`} aria-pressed={trend === t.key} onClick={() => setTrend(t.key)}>
                  {t.title} {{ improving, flat, declining }[t.key].length}
                </button>
              ))}
            </div>
            <div className="trend-grid">
            <Card title="Improving" trend="improving" off={trend !== "improving"} count={improving.length}
              hint="Faster than earlier this season."
              empty={`${who} is improving yet.`}>
              {improving.map((r) => <TrendItem key={r.athlete_id} r={r} />)}
            </Card>
            <Card title="Flat" trend="flat" off={trend !== "flat"} count={flat.length}
              hint="About the same, or slower but trending back up."
              empty={`${who} looks flat right now.`}>
              {flat.map((r) => <TrendItem key={r.athlete_id} r={r} />)}
            </Card>
            <Card title="Declining" trend="declining" off={trend !== "declining"} count={declining.length}
              hint="Slower than earlier this season."
              empty={`${who} is declining.`}>
              {declining.map((r) => <TrendItem key={r.athlete_id} r={r} />)}
            </Card>
            </div>
            </> : <p style={{ margin: "14px 0" }}>{TRENDS_START}{group && data.stats.improving + data.stats.flat + data.stats.declining > 0 ? ` Nobody in ${group} has one yet.` : ""}</p>}
            <HowItWorks>
              The trend compares the best of an athlete&apos;s last {d.recent_races} races with their best before those, this season,
              in the event they raced most. At least {d.trend_pct}% faster is Improving, at least {d.trend_pct}% slower is Declining, and in between is Flat.
              It starts at two races, where it&apos;s the second against the first, so one slow race can make someone Declining. A trend from two races is marked Early.
              From three races on, one slow race doesn&apos;t. Someone slower whose latest race is the fastest of the {d.recent_races} is trending back up, so they count as Flat.
              Ahead or Behind is separate: it&apos;s the season best next to their
              best before the season, or their first race if they have nothing earlier. An athlete can be behind last year&apos;s best and still be improving.
            </HowItWorks>
            </section>
            <Card title="Closest to a PR" only={only} wide={!prCard && !needCard} count={likely}
              all={likely && possible ? `See All ${likely} and ${possible} PR Possible` : undefined}
              hint={<>Predicted to beat their PR by a clear margin. <Link href="/track-record">See Gressen&apos;s Track Record</Link></>}
              how="PR Likely means the predicted time beats the PR by more than Gressen's usual miss. PR Possible means it beats the PR by more than half of that. Most athletes are predicted about even with their PR, so they aren't listed."
              empty={`${who} is predicted clearly under their PR right now.`}>
              {closest.map((r) => (
                <li key={r.athlete_id}>
                  <Link prefetch={false} href={progressLink(r.athlete_id, r.event)} className="home-item">
                    <div className="home-item-main">
                      <b>{r.name}</b>
                      <span className="muted small">{r.event_name} · PR {fmtTime(r.pr)} · Predicted {fmtTime(r.predicted)}</span>
                    </div>
                    {r.chance === "likely" ? <span className="badge pr">PR Likely</span>
                      : <span className="badge grey">PR Possible</span>}
                  </Link>
                </li>
              ))}
            </Card>
            {prCard && <Card title="New PRs" only={only} count={newPrs.length}
              hint={`Races that beat the athlete's earlier best, in the last ${d.recent_pr_days} days of team racing.`}
              empty={`No new PRs${group ? ` in ${group}` : ""} in the last month of racing.`}>
              {newPrs.map((r, i) => <PrItem key={i} r={r} />)}
            </Card>}
            {needCard && <Card title="Need More Races" only={only} wide={prCard} count={needRaces.length}
              hint="Fewer than two track races in any one event in the past year, so their predictions are less certain, or there are none."
              empty={`${who} is short on races.`}>
              {needRaces.map((r) => <NeedItem key={r.athlete_id} r={r} />)}
            </Card>}
          </div>
          <TeamGraph only={only} improving={improving} flat={flat} declining={declining} />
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
              {picked !== g.name && <span className="show-mobile-inline small nowrap group-line">{g.improving + g.flat + g.declining > 0 ? <><b className="good-text">{g.improving}</b> of {g.athletes} Improving</> : "No Trends Yet"}</span>}
              <span className={`muted small nowrap${picked === g.name ? "" : " hide-mobile"}`}>{g.athletes} {g.athletes === 1 ? "Athlete" : "Athletes"}</span>
              <span className="chevron show-mobile-inline" aria-hidden />
            </span>
            <span className="group-stats">
              {g.improving + g.flat + g.declining > 0 ? <>
                <span><b className="good-text">{g.improving}</b> Improving</span>
                <span><b className="warn-text">{g.flat}</b> Flat</span>
                <span><b className="bad-text">{g.declining}</b> Declining</span>
              </> : <span className="small">No Trends Yet</span>}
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

function NeedItem({ r }: { r: NeedsRaces }) {
  return (
    <li>
      <Link prefetch={false} href={`/athletes/${r.athlete_id}`} className="home-item">
        <div className="home-item-main">
          <b>{r.name}</b>
          <span className="muted small">
            {r.last_race ? <>{r.events.join(", ")} · {r.races > 1 && "Last "}{shortDate(r.last_race)}<Est when={r.estimated} /></>
              : r.xc_races ? `${r.xc_races} cross country ${r.xc_races === 1 ? "race" : "races"}`
              : r.raced_before ? "Nothing in the past year" : "Nothing logged yet"}
          </span>
        </div>
        <span className="delta">{r.races === 0 ? "No Track Races" : r.races === 1 ? "1 Race" : "1 Race Each"}</span>
      </Link>
    </li>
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

function Card({ title, only, count, hint, how, all, empty, trend, off, wide, children }: {
  title: string; only?: React.ReactNode; count: number; hint: React.ReactNode; how?: string; /** The See All button's words, when the count leaves some of the list out. */
  all?: string; empty: string; trend?: TrendName;
  /** Phones: another tab is showing. */
  off?: boolean;
  /** Across the page, two names to a row. */
  wide?: boolean; children: React.ReactNode;
}) {
  const items = Array.isArray(children) ? children : [children];
  return (
    <section className={`panel${trend ? ` trend-card ${trend}` : ""}${off ? " off" : ""}${wide ? " across" : ""}`}>
      <div className="row between card-head" style={{ flexWrap: "nowrap" }}>
        {trend ? <h3 className="part" style={{ margin: 0 }}>{title}</h3> : <h2 style={{ margin: 0 }}>{title}{only}</h2>}
        <span className="card-count">{count}</span>
      </div>
      <p className="muted small" style={{ margin: "4px 0 8px" }}>{hint}</p>
      {items.length === 0 ? <p className="muted small">{empty}</p> : <SeeAll items={items} first={wide ? 6 : undefined} label={all} />}
      {how && <HowItWorks>{how}</HowItWorks>}
    </section>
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
                  <Link key={m.athlete_id} prefetch={false} href={progressLink(m.athlete_id, s.event)} className="chip met" title="Season Best">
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
                    <Link prefetch={false} href={progressLink(c.athlete_id, s.event)} className="home-item">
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
