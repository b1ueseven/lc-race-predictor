"use client";

import Link from "next/link";
import { useState } from "react";
import { Est } from "@/components/EstDate";
import { HowItWorks } from "@/components/HowItWorks";
import { LIST_SHOWN, SeeAll } from "@/components/SeeAll";
import { ComingBack, Early, standing, TrendPct } from "@/components/Trend";
import { NewPr, TeamHome, TrendRow } from "@/lib/api";
import { fmtTime, progressLink, shortDate, timeDiff, windClass } from "@/lib/format";

const LISTS = [
  { key: "prs", title: "New PRs", short: "New PRs", look: "improving" },
  { key: "declining", title: "Newly Declining", short: "Declining", look: "declining" },
  { key: "idle", title: "Not Raced Lately", short: "Not Raced", look: "quiet" },
] as const;

/** The first thing on Home: what changed since a coach last looked. Three short lists, or one line when the team isn't racing. */
export function ThisWeek({ data }: { data: TeamHome }) {
  const [tab, setTab] = useState<(typeof LISTS)[number]["key"]>("prs"); // phones only: the one list showing
  const week = data.this_week;
  const d = data.definitions;
  const weeks = Math.round(d.idle_days / 7);
  if (!week) {
    return (
      <section className="panel">
        <Head title="This Week" />
        <p className="muted small" style={{ margin: "4px 0 0" }}>
          {data.last_race ? `Your team's last race was ${shortDate(data.last_race)}. ` : ""}
          Once you log or import a meet, new PRs, athletes who start declining and anyone who hasn&apos;t raced lately show here.
        </p>
      </section>
    );
  }
  const inWeek = new Set(week.new_prs.map(prKey));
  const older = data.recent_prs.filter((r) => !inWeek.has(prKey(r)));
  const count = { prs: week.new_prs.length, declining: week.declining.length, idle: week.idle.length };
  const still = data.declining.length - count.declining;
  const body = {
    prs: (
      <>
        {count.prs === 0 && <p className="muted small">No new PRs this week.</p>}
        <SeeAll first={Math.min(LIST_SHOWN, count.prs)} items={[...week.new_prs, ...older].map((r) => <PrItem key={prKey(r)} r={r} />)}
          label={older.length ? `See All ${count.prs + older.length} From the Last ${d.recent_pr_days} Days` : undefined} />
      </>
    ),
    declining: (
      <>
        {count.declining === 0 && <p className="muted small">Nobody started declining this week.</p>}
        <SeeAll items={week.declining.map((r) => <TrendItem key={r.athlete_id} r={r} />)} />
        {still > 0 && <p className="muted small week-note">{still} more {still === 1 ? "was" : "were"} already declining. See Trends below.</p>}
      </>
    ),
    idle: (
      <>
        {count.idle === 0 && <p className="muted small">Everyone who raced this season has raced in the last {weeks} weeks.</p>}
        <SeeAll items={week.idle.map((r) => (
          <li key={r.athlete_id}>
            <Link prefetch={false} href={progressLink(r.athlete_id, r.event)} className="home-item">
              <div className="home-item-main">
                <b>{r.name}</b>
                <span className="muted small">{r.event_name} · {shortDate(r.last_race)}{r.meet ? ` · ${r.meet}` : ""}</span>
              </div>
              <span className="delta">{r.days} Days</span>
            </Link>
          </li>
        ))} />
      </>
    ),
  };
  return (
    <section className="panel trends week">
      <Head title={week.current ? "This Week" : "Last Week of Racing"} dates={`${day(week.start)} to ${day(week.end)}`} />
      <div className="tabs trend-tabs show-mobile">
        {LISTS.map((l) => (
          <button type="button" key={l.key} className={`${l.look}${tab === l.key ? " active" : ""}`} aria-pressed={tab === l.key} onClick={() => setTab(l.key)}>
            {l.short} {count[l.key]}
          </button>
        ))}
      </div>
      <div className="trend-grid">
        {LISTS.map((l) => (
          <section key={l.key} className={`panel trend-card ${l.look}${tab === l.key ? "" : " off"}`}>
            <div className="row between card-head" style={{ flexWrap: "nowrap" }}>
              <h3 className="part" style={{ margin: 0 }}>{l.title}</h3>
              <span className="card-count">{count[l.key]}</span>
            </div>
            {body[l.key]}
          </section>
        ))}
      </div>
      {week.unknown_dates > 0 && (
        <p className="muted small" style={{ margin: "14px 0 0" }}>
          {week.unknown_dates} {week.unknown_dates === 1 ? "athlete's latest race has an estimated date, so they're" : "athletes' latest races have estimated dates, so they're"} left out here.{" "}
          <Link href="/import/dates">Fix Dates</Link>
        </p>
      )}
      <HowItWorks>
        Newly Declining means this week&apos;s races turned an athlete&apos;s trend to Declining: the best of their last {d.recent_races} races
        in their main event is at least {d.trend_pct}% slower than their best earlier this season.
        With only two races, it&apos;s the second against the first, marked Early. Not Raced Lately means they
        raced this season, but not in the last {weeks} weeks.
      </HowItWorks>
    </section>
  );
}

function Head({ title, dates }: { title: string; dates?: string }) {
  return (
    <div className="row between" style={{ flexWrap: "nowrap" }}>
      <h2 style={{ margin: 0 }}>{title}{dates && <span className="small only week-dates nowrap"> {dates}</span>}</h2>
      <Link href="/import"><button className="secondary nowrap">Import<span className="hide-mobile"> Results</span></button></Link>
    </div>
  );
}

/** "4/16" from "2026-04-16". */
const day = (iso: string) => iso.split("-").slice(1).map(Number).join("/");

const prKey = (r: NewPr) => `${r.athlete_id}-${r.event}-${r.date}-${r.mark}`;

export function PrItem({ r }: { r: NewPr }) {
  return (
    <li>
      <Link prefetch={false} href={progressLink(r.athlete_id, r.event)} className="home-item">
        <div className="home-item-main">
          <b>{r.name}</b>
          <span className="muted small">{r.event_name} · {shortDate(r.date)}<Est when={r.estimated} />{r.meet ? ` · ${r.meet}` : ""}</span>
        </div>
        <div className="home-item-side">
          <b className={windClass(r.wind)}>{fmtTime(r.mark)}</b>
          <span className="delta good">{timeDiff(-r.improvement)}</span>
        </div>
      </Link>
    </li>
  );
}

export function TrendItem({ r }: { r: TrendRow }) {
  return (
    <li>
      <Link prefetch={false} href={progressLink(r.athlete_id, r.event)} className="home-item">
        <div className="home-item-main">
          <b>{r.name}{r.early && <Early />}</b>
          <span className="item-time">{r.event_name} SB <b>{fmtTime(r.season_best)}</b></span>
          <span className="muted small">{standing(r.pct, r.baseline_label)}</span>
          {r.coming_back && <ComingBack />}
        </div>
        <TrendPct r={r} />
      </Link>
    </li>
  );
}
