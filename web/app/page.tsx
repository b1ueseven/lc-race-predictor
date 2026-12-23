"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { HowItWorks } from "@/components/HowItWorks";
import CalendarNotice from "@/components/CalendarNotice";
import Shell from "@/components/Shell";
import { TeamHero } from "@/components/TeamHero";
import { api, GroupSummary, Meta, Standard, StandardView, TeamHome, TrendRow } from "@/lib/api";
import { fmtTime, longDate, parseTime, sexLabel, shortDate, windClass } from "@/lib/format";

const pct = (p: number) => `${p > 0 ? "+" : p < 0 ? "−" : ""}${Math.abs(p).toFixed(1)}%`;
const secs = (s: number) => `${s > 0 ? "+" : "−"}${fmtTime(Math.abs(s))}`;

function Home() {
  const [data, setData] = useState<TeamHome | null>(null);
  const [error, setError] = useState("");
  const [group, setGroup] = useState(""); // the lists below narrow to this event group
  const load = () => api<TeamHome>("/team/home").then(setData).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  if (error) return <div className="err">{error}</div>;
  if (!data) return <div className="muted">Loading…</div>;
  const d = data.definitions;
  const empty = data.stats.athletes === 0;
  const inGroup = (r: { groups: string[] }) => !group || r.groups.includes(group);
  const improving = data.improving.filter(inGroup), flat = data.flat.filter(inGroup);
  const closest = data.closest_pr.filter(inGroup), newPrs = data.recent_prs.filter(inGroup);
  const who = group ? `Nobody in ${group}` : "Nobody";

  return (
    <div className="stack">
      <TeamHero team={data.team} stats={data.stats} seasonLabel={data.season.label}
        onChange={(team) => setData({ ...data, team })} />

      <CalendarNotice />
      {!empty && <NextMeet meet={data.next_meet} />}

      <div className="row between">
        <div>
          <h2 style={{ margin: 0 }}>{data.season.label}</h2>
          {data.season_note && <div className="muted small">{data.season_note}</div>}
        </div>
        <Link href="/roster"><button className="secondary">Open Roster</button></Link>
      </div>

      {empty ? (
        <div className="panel">
          <p style={{ marginTop: 0 }}>No athletes yet. Add your roster to see who&apos;s improving, who&apos;s flat and who&apos;s closest to a PR.</p>
          <div className="row">
            <Link href="/import/athletic"><button>Import from Athletic.net</button></Link>
            <Link href="/import"><button className="secondary">Import Spreadsheet</button></Link>
          </div>
        </div>
      ) : (
        <>
          {(data.groups.length > 0 || data.few_races > 0) && <Groups groups={data.groups} ungrouped={data.ungrouped} fewRaces={data.few_races} picked={group} onPick={setGroup} />}
          <div className="home-grid" key={group}>
            <Card title="Improving" tone="good" count={improving.length}
              hint={`Season best at least ${d.improving_pct}% faster than before the season, in their main event.`}
              empty={`${who} is ahead of their pre-season best yet.`}>
              {improving.map((r) => <TrendItem key={r.athlete_id} r={r} tone="good" />)}
            </Card>
            <Card title="Flat" tone="warn" count={flat.length}
              hint={`${d.flat_races}+ races in their main event, and less than ${d.improving_pct}% faster than before the season.`}
              empty={`${who} looks flat right now.`}>
              {flat.map((r) => <TrendItem key={r.athlete_id} r={r} tone="warn" />)}
            </Card>
            <Card title="Closest to a PR" count={closest.length}
              hint={`Most Likely time within ${d.pr_window_pct}% of their all-time best.`}
              how="PR Likely means the Most Likely time beats the PR by more than the app's usual miss. PR Possible means it beats the PR by less than that. Otherwise the gap to the PR is shown."
              empty={`${who} has a predicted time near their PR yet.`}>
              {closest.map((r) => (
                <li key={r.athlete_id}>
                  <Link href={`/athletes/${r.athlete_id}`} className="home-item">
                    <div className="home-item-main">
                      <b>{r.name}</b>
                      <span className="muted small">{r.event_name} · PR {fmtTime(r.pr)} · Most Likely {fmtTime(r.predicted)}</span>
                    </div>
                    {r.chance === "likely" ? <span className="badge pr">PR Likely</span>
                      : r.chance === "possible" ? <span className="badge grey">PR Possible</span>
                      : <span className="delta">{secs(r.gap)}</span>}
                  </Link>
                </li>
              ))}
            </Card>
            <Card title="New PRs" count={newPrs.length}
              hint={`Races that beat the athlete's earlier best, in the last ${d.recent_pr_days} days of team racing.`}
              empty={`No new PRs${group ? ` in ${group}` : ""} in the last month of racing.`}>
              {newPrs.map((r, i) => (
                <li key={`${r.athlete_id}-${r.event}-${i}`}>
                  <Link href={`/athletes/${r.athlete_id}`} className="home-item">
                    <div className="home-item-main">
                      <b>{r.name}</b>
                      <span className="muted small">{r.event_name} · {shortDate(r.date)}{r.meet ? ` · ${r.meet}` : ""}</span>
                    </div>
                    <div className="home-item-side">
                      <b className={`mono ${windClass(r.wind) ?? ""}`}>{fmtTime(r.mark)}</b>
                      <span className="delta good">{secs(-r.improvement)}</span>
                    </div>
                  </Link>
                </li>
              ))}
            </Card>
          </div>
          <Standards views={data.standards} windowPct={d.standard_window_pct} onChange={load} />
          {/* Phone and small tablet menus have no room for a seventh link, so Track Record is reached from here. */}
          <div className="panel next-meet show-track">
            <div><h2 style={{ margin: 0 }}>Track Record</h2><div className="muted small">How close the app has come to real results.</div></div>
            <Link href="/track-record"><button className="secondary">Open</button></Link>
          </div>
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
          <div className="muted small">Pick a group to see only its athletes in the lists below.</div>
        </div>
        {picked && (
          <div className="row">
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
              <b>{g.name}</b>
              <span className="muted small nowrap">{g.athletes} {g.athletes === 1 ? "Athlete" : "Athletes"}</span>
            </span>
            <span className="group-stats">
              <span><b className="good-text">{g.improving}</b> Improving</span>
              <span><b className="warn-text">{g.flat}</b> Flat</span>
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
      <div className="panel next-meet">
        <div><h2 style={{ margin: 0 }}>Next Meet</h2><div className="muted small">No upcoming meets yet.</div></div>
        <Link href="/meets"><button className="secondary">Add a Meet</button></Link>
      </div>
    );
  }
  const when = meet.days === 0 ? "Today" : meet.days === 1 ? "Tomorrow" : `In ${meet.days} Days`;
  return (
    <div className="panel next-meet">
      <div style={{ minWidth: 0 }}>
        <div className="muted small">Next Meet · {when}</div>
        <h2 style={{ margin: "2px 0" }}>{meet.name}{meet.championship && <span className="badge" style={{ marginLeft: 8 }}>Championship</span>}</h2>
        <div className="muted small">
          {longDate(meet.date)} · {meet.venue === "indoor" ? "Indoor" : "Outdoor"} · {meet.entries} {meet.entries === 1 ? "Entry" : "Entries"} · {meet.relays} {meet.relays === 1 ? "Relay" : "Relays"}
        </div>
      </div>
      <Link href={`/meets/${meet.id}`}><button>{meet.entries || meet.relays ? "Open Meet" : "Plan Entries"}</button></Link>
    </div>
  );
}

function Card({ title, count, hint, how, empty, tone, children }: {
  title: string; count: number; hint: string; how?: string; empty: string; tone?: "good" | "warn"; children: React.ReactNode;
}) {
  const items = Array.isArray(children) ? children : [children];
  return (
    <section className={`panel home-card${tone ? ` ${tone}` : ""}`}>
      <div className="row between" style={{ flexWrap: "nowrap" }}>
        <h2 style={{ margin: 0 }}>{title}</h2>
        <span className="badge grey">{count}</span>
      </div>
      <p className="muted small" style={{ margin: "4px 0 8px" }}>{hint}</p>
      {items.length === 0 ? <p className="muted small">{empty}</p> : <SeeAll items={items} />}
      {how && <HowItWorks>{how}</HowItWorks>}
    </section>
  );
}

function TrendItem({ r, tone }: { r: TrendRow; tone: "good" | "warn" }) {
  return (
    <li>
      <Link href={`/athletes/${r.athlete_id}`} className="home-item">
        <div className="home-item-main">
          <b>{r.name}</b>
          <span className="muted small">
            {r.event_name} · SB {fmtTime(r.season_best)} · {r.baseline_label} {fmtTime(r.baseline)}
          </span>
          {r.note && <span className="muted small">{r.note}</span>}
        </div>
        <Spark values={r.recent} tone={tone} label={`${r.event_name} Races: ${r.recent.map(fmtTime).join(", ")}`} />
        <span className={`delta ${tone === "good" ? "good" : ""}`} title={`Season Best vs ${r.baseline_label}`}>{pct(r.pct)}</span>
      </Link>
    </li>
  );
}

/** Last few races in the main event. Faster is higher, so improving lines go up. */
function Spark({ values, tone, label }: { values: number[]; tone: "good" | "warn"; label: string }) {
  if (values.length < 2) return <span className="spark" />;
  const w = 64, h = 24, pad = 4;
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const pts = values.map((v, i) => [pad + (i * (w - 2 * pad)) / (values.length - 1), pad + ((v - lo) / span) * (h - 2 * pad)]);
  const last = pts[pts.length - 1];
  return (
    <svg className={`spark ${tone}`} width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={label}>
      <title>{label}</title>
      <polyline points={pts.map((p) => p.join(",")).join(" ")} fill="none" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={last[0]} cy={last[1]} r={3} />
    </svg>
  );
}

// ---- standards ---------------------------------------------------------------

function Standards({ views, windowPct, onChange }: { views: StandardView[]; windowPct: number; onChange: () => void }) {
  const [adding, setAdding] = useState(false);
  const [allMet, setAllMet] = useState<Set<number>>(new Set());
  const toggleMet = (id: number) => setAllMet((prev) => {
    const next = new Set(prev);
    if (!next.delete(id)) next.add(id);
    return next;
  });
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
            Your league, district or state standards and team goals. Close means a Most Likely time (or season best) within {windowPct}%.
          </div>
        </div>
        <button className={adding ? "secondary" : undefined} onClick={() => setAdding(!adding)}>{adding ? "Cancel" : "Add Mark"}</button>
      </div>
      {adding && (
        <form className="form" onSubmit={add} style={{ marginTop: 14 }}>
          <label className="wide">Name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="District Qualifier" required maxLength={80} /></label>
          <label>Event
            <select value={f.event} onChange={(e) => setF({ ...f, event: e.target.value })}>
              {events.map((ev) => <option key={ev.code} value={ev.code}>{ev.name}</option>)}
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
            <div className="row between" style={{ flexWrap: "nowrap" }}>
              <div>
                <b>{s.name}</b>
                <div className="muted small">{s.sex ? `${sexLabel(s.sex)} ` : ""}{s.event_name} · {fmtTime(s.mark)}</div>
              </div>
              <button className="ghost small" onClick={() => remove(s)} aria-label={`Remove ${s.name}`}>Remove</button>
            </div>
            {s.met.length > 0 && (
              <div className="chips">
                {(allMet.has(s.id) ? s.met : s.met.slice(0, LIST_SHOWN)).map((m) => (
                  <Link key={m.athlete_id} href={`/athletes/${m.athlete_id}`} className="chip met" title="Season Best">
                    ✓ {m.name} <span className="mono">{fmtTime(m.season_best)}</span>
                  </Link>
                ))}
                {s.met.length > LIST_SHOWN && (
                  <button type="button" className="link small" onClick={() => toggleMet(s.id)}>
                    {allMet.has(s.id) ? "Show Fewer" : `See All ${s.met.length} Who Hit It`}
                  </button>
                )}
              </div>
            )}
            {s.close.length > 0 ? (
              <SeeAll noun=" Close" items={s.close.map((c) => (
                  <li key={c.athlete_id}>
                    <Link href={`/athletes/${c.athlete_id}`} className="home-item">
                      <div className="home-item-main">
                        <b>{c.name}</b>
                        <span className="muted small">
                          {[c.predicted !== null && `Most Likely ${fmtTime(c.predicted)}`, c.season_best !== null && `SB ${fmtTime(c.season_best)}`].filter(Boolean).join(" · ")}
                        </span>
                      </div>
                      <span className={`delta ${c.gap <= 0 ? "good" : ""}`}>{c.gap <= 0 ? "On Pace" : secs(c.gap)}</span>
                    </Link>
                  </li>
                ))} />
            ) : s.met.length === 0 && <p className="muted small" style={{ margin: "8px 0 0" }}>Nobody within {windowPct}% yet.</p>}
          </div>
        ))}
      </div>
    </section>
  );
}

export default function Page() {
  return <Shell><Home /></Shell>;
}
