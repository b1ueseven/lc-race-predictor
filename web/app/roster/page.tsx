"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Fragment, useEffect, useMemo, useState } from "react";
import { EVENT_GROUPS, GroupFields, groupLabel } from "@/components/EventGroups";
import { HowItWorks } from "@/components/HowItWorks";
import { PageTop } from "@/components/PageTop";
import Shell from "@/components/Shell";
import { SeasonBar } from "@/components/Seasons";
import { api, Athlete, Summary, TeamSeasons } from "@/lib/api";
import { eventName, fmtTime, sexLabel } from "@/lib/format";

type Row = Athlete & { summary: Summary; season_bests: Record<string, number> };

/** Shortest event first, cross country last. */
const metres = (e: string) => (e.startsWith("xc:") ? 1e6 : 0) + (e === "mile" ? 1609 : e === "2mile" ? 3219 : parseInt(e.replace("xc:", ""), 10));
const byDistance = (a: string, b: string) => metres(a) - metres(b) || a.localeCompare(b);

function topBests(b: Record<string, number>) {
  return Object.entries(b ?? {}).slice(0, 3).map(([k, v]) => ({
    key: k, label: eventName(k), value: v,
  }));
}

function keyPredictions(s: Summary) {
  if (!s) return [];
  const own = s.own.filter((e) => e in s.predictions);
  const events = own.length ? own : Object.keys(s.predictions);
  return events.slice(0, 3).map((e) => ({ event: e, value: s.predictions[e][0] }));
}

/** Which times the table shows, one column per event. */
type View = "predicted" | "best";
/** "predicted:800m" and "best:800m" sort by one event's column while every event is showing. */
type SortKey = "name" | "sex" | "grad" | "group" | "behind" | View | `${View}:${string}`;
type Sort = { key: SortKey; desc: boolean };

const lastName = (r: Row) => `${r.last_name || r.first_name} ${r.first_name}`.toLowerCase();
/** The app's time for one event, only where the athlete has raced it in the past year. */
const predictedIn = (r: Row, event: string) => (r.summary?.own.includes(event) ? r.summary.predictions[event]?.[0] ?? null : null);
/** The times in a row: events raced in the past year, or every prediction for someone with none of those. */
function timesIn(r: Row, view: View): Record<string, number> {
  if (view === "best") return r.season_bests ?? {};
  if (!r.summary) return {};
  const own = r.summary.own.filter((e) => e in r.summary!.predictions);
  return Object.fromEntries((own.length ? own : Object.keys(r.summary.predictions)).map((e) => [e, r.summary!.predictions[e][0]]));
}
const flagged = (r: Row) => (r.summary?.limiter && r.summary.limiter !== "Balanced" ? r.summary.limiter : null);

function sortValue(r: Row, key: SortKey, event: string): string | number | null {
  const at = key.indexOf(":");
  if (at > 0) return timesIn(r, key.slice(0, at) as View)[key.slice(at + 1)] ?? null;
  switch (key) {
    case "name": return lastName(r);
    case "sex": return sexLabel(r.sex);
    case "grad": return r.grad_year;
    case "group": return groupLabel(r).toLowerCase() || null;
    case "behind": return flagged(r);
    case "predicted": return predictedIn(r, event);
    case "best": return r.season_bests[event] ?? null;
    default: return null;
  }
}

/** Blanks always go last, whichever way the column is sorted; ties go by last name. */
function sortRows(rows: Row[], { key, desc }: Sort, event: string) {
  return [...rows].sort((a, b) => {
    const x = sortValue(a, key, event), y = sortValue(b, key, event);
    if (x === null || y === null) return x === y ? lastName(a).localeCompare(lastName(b)) : x === null ? 1 : -1;
    const d = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y));
    return (desc ? -d : d) || lastName(a).localeCompare(lastName(b));
  });
}

function Roster() {
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [seasons, setSeasons] = useState<TeamSeasons | null>(null);
  const [showInactive, setShowInactive] = useState(false);
  const [q, setQ] = useState("");
  const [sex, setSex] = useState("");
  const [group, setGroup] = useState("");
  const [event, setEvent] = useState("");
  const [sort, setSort] = useState<Sort>({ key: "name", desc: false });
  const [filtering, setFiltering] = useState(false); // phones only: the filters are always out on a computer
  const [view, setView] = useState<View>("predicted");
  const [seasonOpen, setSeasonOpen] = useState(false); // computers only: phones have it behind Filter
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ first_name: "", last_name: "", sex: "M", grad_year: "", event_group: "", event_group_2: "" });

  useEffect(() => { api<TeamSeasons>("/seasons").then(setSeasons).catch((e) => setError(e.message)); }, []);
  // The home page's group summary opens the roster on one group.
  useEffect(() => { setGroup(new URLSearchParams(window.location.search).get("group") ?? ""); }, []);
  const seasonId = seasons?.current_season_id;
  useEffect(() => {
    if (!seasonId) return;
    api<Row[]>(`/athletes?include_inactive=${showInactive}&season_id=${seasonId}`).then(setRows).catch((e) => setError(e.message));
  }, [showInactive, seasonId]);
  const seasonLabel = seasons?.seasons.find((s) => s.id === seasonId)?.label ?? "";

  const groups = useMemo(
    () => {
      const used = new Set((rows ?? []).flatMap((r) => [r.event_group, r.event_group_2]).filter(Boolean)) as Set<string>;
      return [...EVENT_GROUPS.filter((g) => used.has(g)), ...Array.from(used).filter((g) => !EVENT_GROUPS.includes(g)).sort()];
    },
    [rows],
  );
  // Events someone on the roster has raced (this season, or in the past year), in the order of the event list.
  const events = useMemo(() => {
    const raced = new Set((rows ?? []).flatMap((r) => [...(r.summary?.own ?? []), ...Object.keys(r.season_bests ?? {})]));
    return Array.from(raced).sort(byDistance);
  }, [rows]);
  const shown = sortRows((rows ?? []).filter(
    (r) =>
      (!event || predictedIn(r, event) !== null || r.season_bests[event] !== undefined) &&
      (!q || r.name.toLowerCase().includes(q.toLowerCase())) &&
      (!sex || r.sex === sex) &&
      (!group || r.event_group === group || r.event_group_2 === group),
  ), sort, event);
  // One column per event, so a time always sits under its event and reads straight down.
  const columns = Array.from(new Set(shown.flatMap((r) => Object.keys(timesIn(r, view))))).sort(byDistance);

  function pickView(v: View) {
    setView(v);
    // Keep ranking by the same event, unless nobody has a time for it here.
    const at = sort.key.indexOf(":");
    if (at < 0) return;
    const e = sort.key.slice(at + 1);
    setSort((rows ?? []).some((r) => e in timesIn(r, v)) ? { ...sort, key: `${v}:${e}` } : { key: "name", desc: false });
  }

  // Picking an event ranks the roster by it; going back to all events returns to names.
  function pickEvent(e: string) {
    setEvent(e);
    if (e) setSort({ key: (rows ?? []).some((r) => predictedIn(r, e) !== null) ? "predicted" : "best", desc: false });
    else if (sort.key.startsWith("predicted") || sort.key.startsWith("best")) setSort({ key: "name", desc: false });
  }
  const th = (key: SortKey, label: string, className?: string) => (
    <th className={className} aria-sort={sort.key === key ? (sort.desc ? "descending" : "ascending") : undefined}>
      <button type="button" className="sort" onClick={() => setSort({ key, desc: sort.key === key && !sort.desc })}>
        {label}<span aria-hidden>{sort.key === key ? (sort.desc ? " ↓" : " ↑") : ""}</span>
      </button>
    </th>
  );

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const a = await api<Athlete>("/athletes", {
        method: "POST",
        json: { ...form, grad_year: form.grad_year ? Number(form.grad_year) : null, event_group: form.event_group || null,
          event_group_2: form.event_group_2 || null },
      });
      router.push(`/athletes/${a.id}`);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  // Behind Change Season on a computer; behind the Filter button on phones.
  const seasonBox = seasons && (
    <>
      <SeasonBar data={seasons} onChange={setSeasons} />
      <HowItWorks>
        The current season is what athlete pages, season bests and formulas use. Automatic follows the calendar: cross
        country from August to December 9, indoor from December 10 through February, outdoor from March to July. Pick a
        season to stay on it.
      </HowItWorks>
    </>
  );
  const filtersOn = [sex, group, event, showInactive].filter(Boolean).length;

  return (
    <div className="stack roster">
      <PageTop title="Roster" sub={rows ? `${rows.length} athletes${seasonLabel ? ` · ${seasonLabel}` : ""}` : "Loading…"}>
        {seasons && <button type="button" className="secondary hide-mobile" aria-expanded={seasonOpen} onClick={() => setSeasonOpen(!seasonOpen)}>Change Season</button>}
        <Link href="/import"><button className="secondary">Import</button></Link>
        <button onClick={() => setAdding(!adding)}>Add Athlete</button>
      </PageTop>

      {seasons && seasonOpen && (
        <div className="hide-mobile">{seasonBox}</div>
      )}

      {adding && (
        <form className="panel form" onSubmit={add}>
          <label>First Name<input value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} required /></label>
          <label>Last Name<input value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} /></label>
          <label>Boys / Girls
            <select value={form.sex} onChange={(e) => setForm({ ...form, sex: e.target.value })}>
              <option value="M">Boys</option><option value="F">Girls</option>
            </select>
          </label>
          <label>Grad Year<input inputMode="numeric" value={form.grad_year} onChange={(e) => setForm({ ...form, grad_year: e.target.value })} /></label>
          <GroupFields group={form.event_group} second={form.event_group_2}
            onChange={(event_group, event_group_2) => setForm({ ...form, event_group, event_group_2 })} />
          <button>Save</button>
        </form>
      )}
      {error && <div className="err">{error}</div>}

      <div>
        <div className={`row filters${filtering ? " open" : ""}`}>
          <input placeholder="Search Name" aria-label="Search name" value={q} onChange={(e) => setQ(e.target.value)} />
          <button type="button" className="secondary show-mobile" aria-expanded={filtering} onClick={() => setFiltering(!filtering)}>
            {filtering ? "Done" : `Filter${filtersOn ? ` (${filtersOn})` : ""}`}
          </button>
          <select value={sex} onChange={(e) => setSex(e.target.value)} aria-label="Boys or girls">
            <option value="">Boys and Girls</option><option value="M">Boys</option><option value="F">Girls</option>
          </select>
          <select value={group} onChange={(e) => setGroup(e.target.value)} aria-label="Event group">
            <option value="">All Event Groups</option>
            {groups.map((g) => <option key={g}>{g}</option>)}
          </select>
          <select value={event} onChange={(e) => pickEvent(e.target.value)} aria-label="Event">
            <option value="">All Events</option>
            {events.map((e) => <option key={e} value={e}>{eventName(e)}</option>)}
          </select>
          <select className="show-mobile" value={`${sort.key}${sort.desc ? ":desc" : ""}`} aria-label="Sort"
            onChange={(e) => { const [key, d] = e.target.value.split(":"); setSort({ key: key as SortKey, desc: d === "desc" }); }}>
            {event && <option value="predicted">Sort: Predicted</option>}
            {event && <option value="best">Sort: Season Best</option>}
            <option value="name">Sort: Last Name</option>
            <option value="name:desc">Sort: Last Name, Z–A</option>
            <option value="grad">Sort: Grad Year</option>
            <option value="grad:desc">Sort: Grad Year, Newest</option>
            <option value="group">Sort: Event Group</option>
            <option value="behind">Sort: Furthest Behind</option>
          </select>
          <label className="check"><input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} />Show Inactive</label>
          <div className="show-mobile filter-season">{seasonBox}</div>
          {!event && (
            <div className="tabs hide-mobile">
              {([["predicted", "Predicted"], ["best", "Season Bests"]] as const).map(([v, label]) => (
                <button type="button" key={v} className={view === v ? "active" : undefined} aria-pressed={view === v} onClick={() => pickView(v)}>{label}</button>
              ))}
            </div>
          )}
        </div>
        {rows && rows.length === 0 ? (
          <p className="muted">No athletes yet. Add one, or import your roster.</p>
        ) : (
          <>
          <ul className="cards show-mobile">
            {shown.map((r) => (
              <li key={r.id}>
                <Link href={`/athletes/${r.id}`} className="card">
                  <div className="row between" style={{ flexWrap: "nowrap" }}>
                    <b>{r.name}</b>
                    <span className="muted small nowrap">{[sexLabel(r.sex), r.grad_year, !r.active && "Inactive"].filter(Boolean).join(" · ")}</span>
                  </div>
                  <div className={`card-line${event || !keyPredictions(r.summary).length ? " few" : ""}`}>
                    {event ? (
                      <>
                        <span>Predicted <b>{fmtTime(predictedIn(r, event)) || "–"}</b></span>
                        <span>SB <b>{fmtTime(r.season_bests[event]) || "–"}</b></span>
                      </>
                    ) : keyPredictions(r.summary).map((p) => <span key={p.event}>{eventName(p.event)} <b>{fmtTime(p.value)}</b></span>)}
                    {!event && !keyPredictions(r.summary).length && (topBests(r.season_bests).length
                      ? topBests(r.season_bests).map((b) => <span key={b.key}>SB {b.label} <b>{fmtTime(b.value)}</b></span>)
                      : <span className="muted">No marks yet</span>)}
                  </div>
                </Link>
              </li>
            ))}
          </ul>
          <div className="table-scroll hide-mobile"><table className="roster-table">
            <thead>
              <tr>
                {th("name", "Name")}{th("sex", "Team")}{th("grad", "Grad", "col-grad")}{th("group", "Group", "col-group")}
                {(event || view === "predicted") && th("behind", "Furthest Behind", "col-behind")}
                {event ? <>{th("predicted", `${eventName(event)} Predicted`, "num")}{th("best", "Season Best", "num")}</>
                  : columns.map((e) => <Fragment key={e}>{th(`${view}:${e}`, eventName(e), "num")}</Fragment>)}
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id} className="clickable" onClick={() => router.push(`/athletes/${r.id}`)}>
                  <td><Link href={`/athletes/${r.id}`}>{r.name}</Link>{!r.active && <span className="badge grey" style={{ marginLeft: 6 }}>Inactive</span>}</td>
                  <td>{sexLabel(r.sex)}</td>
                  <td className="col-grad">{r.grad_year ?? ""}</td>
                  <td className="col-group">{groupLabel(r)}</td>
                  {(event || view === "predicted") && <td className={`col-behind${flagged(r) ? " on" : ""}`}>{r.summary?.limiter ?? ""}</td>}
                  {event ? (
                    <>
                      <td className="num time">{fmtTime(predictedIn(r, event)) || "—"}</td>
                      <td className="num time">{fmtTime(r.season_bests[event]) || "—"}</td>
                    </>
                  ) : (
                    !Object.keys(timesIn(r, view)).length
                      ? <td className="muted small" colSpan={columns.length}>{view === "best" ? "No races this season" : r.summary ? "No races in the past year" : "No marks yet"}</td>
                      : columns.map((e) => <td key={e} className="num time">{fmtTime(timesIn(r, view)[e])}</td>)
                  )}
                </tr>
              ))}
            </tbody>
          </table></div>
          {rows && shown.length === 0 && <p className="muted">No athletes match.</p>}
          </>
        )}
      </div>
    </div>
  );
}

export default function Page() {
  return <Shell><Roster /></Shell>;
}
