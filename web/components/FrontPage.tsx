"use client";

import Link from "next/link";
import { APP_NAME, Wordmark } from "@/components/Brand";
import { DemoButton } from "@/components/Demo";
import { OpportunityPanel } from "@/components/Insights";
import { RaceChart } from "@/components/ProgressChart";
import { ThemePicker } from "@/components/Theme";
import { TrendPct } from "@/components/Trend";
import { Profile, ProgressEvent, TrendName, TrendRow } from "@/lib/api";
import { TermsLinks } from "@/components/Terms";
import { freeLength, PLANNED_OFFER, useSignupInfo } from "@/lib/founding";
import { eventName, fmtTime, listOf, PREDICTED_EVENTS } from "@/lib/format";
import { DATA, VERSUS } from "@/lib/front-numbers";
import sample from "@/lib/front-sample.json";

/*
 * What someone sees before they log in: what the app does, how close it has come, and a way in. Accuracy
 * is the proof, not the pitch: the page leads with what a coach would miss across a big roster. Every
 * example is the demo team's own screen, drawn with the app's components from numbers the app worked out
 * (lib/front-sample.json, made by server/coach_api/demo.py), so it follows the visitor's color and theme.
 */

const n = (x: number) => x.toLocaleString("en-US");
const about = (x: number, to = 1000) => n(Math.round(x / to) * to);
const chart = sample.chart.event as unknown as ProgressEvent;
const entries = sample.entries;

/** The bend of a track with its lane numbers. Decoration only. */
function Lanes() {
  const lanes = Array.from({ length: 9 }, (_, i) => 150 + i * 46);
  return (
    <svg className="front-lanes" viewBox="0 0 620 560" aria-hidden>
      {lanes.map((r) => <path key={r} d={`M ${620 - r} 560 A ${r} ${r} 0 0 1 620 ${560 - r}`} />)}
      <line x1={620 - lanes[8]} y1={520} x2={620 - lanes[0]} y2={520} />
      {lanes.slice(0, 5).map((r, i) => <text key={r} x={620 - r - 23} y={506} textAnchor="middle">{i + 1}</text>)}
    </svg>
  );
}

function Trend({ rows, title, trend }: { rows: TrendRow[]; title: string; trend: TrendName }) {
  return (
    <div className={`panel trend-card ${trend}`}>
      <h3 className="part" style={{ margin: "0 0 4px" }}>{title}</h3>
      <ul className="home-list">
        {rows.map((r) => (
          <li key={r.athlete_id} className="front-trend">
            <div className="home-item-main">
              <b>{r.name}</b>
              <span className="muted small">{r.event_name} · SB {fmtTime(r.season_best)}</span>
            </div>
            <TrendPct r={r} />
          </li>
        ))}
      </ul>
    </div>
  );
}

/** One number, what it is beside it, and what it means underneath. */
function Figure({ value, label, children }: { value: string; label: string; children: React.ReactNode }) {
  return (
    <div className="front-figure">
      <h3><b>{value}</b> {label}</h3>
      <p>{children}</p>
    </div>
  );
}

export default function FrontPage() {
  const info = useSignupInfo();
  const offer = info?.founding;
  // The price shows before spots open too, and in the page's first HTML, before the server has answered.
  const { spots, free_months } = offer ?? info?.planned ?? PLANNED_OFFER;
  const price = `The first ${spots} teams get Gressen free for ${freeLength(free_months)}.`;
  return (
    <div className="front">
      <div className="front-topbar">
        <header className="front-top">
          <Wordmark className="front-brand" />
          <span className="front-top-actions">
            <ThemePicker compact />
            <Link href="/login" className="front-login">Login</Link>
          </span>
        </header>
      </div>
      <div className="front-field">
        <Lanes />
        <div className="front-hero">
          <h1>What are your athletes capable of becoming?</h1>
          <p>
            On a big roster, it&apos;s easy to miss who&apos;s slipping, who&apos;s close to a PR and who has a faster event in
            them. {APP_NAME} checks every athlete from the 100m to the 1600m, using the races you log and any sprint workouts you add,
            and shows you where to look first.
          </p>
          <div className="front-cta">
            <DemoButton className="front-go">Try the Demo Team</DemoButton>
            {offer && <Link href="/join" className="front-second">{offer.full ? "Join the Waitlist" : "Request a Spot"}</Link>}
            <span className="small">
              {!offer?.full && <b>{price} </b>}
              The demo needs no account. It&apos;s the whole app, with made-up athletes.
            </span>
          </div>
        </div>
      </div>

      <main className="front-main">
        <section>
          <h2>Start with what you already have</h2>
          <div className="front-facts">
            <div>
              <h3 className="part">Bring in past results</h3>
              <p>Paste a season from Athletic.net or upload a spreadsheet. New athletes are added to your roster as it goes.</p>
            </div>
            <div>
              <h3 className="part">Log a whole practice at once</h3>
              <p>Enter one workout, tick who ran it and type their times, on a phone or a computer.</p>
            </div>
            <div>
              <h3 className="part">No athlete accounts</h3>
              <p>Only coaches log in, so there&apos;s nothing for athletes or parents to set up.</p>
            </div>
          </div>
        </section>

        <section className="front-split wide">
          <div className="front-words">
            <h2>See who&apos;s improving and who isn&apos;t</h2>
            <p>
              You probably know how your top athletes are doing. After each meet you log, the team page shows you the rest of the
              roster too: who is getting faster lately, who has stalled or slipped, who is close to a PR and how each
              event group is doing.
            </p>
            <p style={{ marginTop: 12 }}>
              <b>What&apos;s covered:</b> every running event gets a trend once an athlete has raced it three times in a season, and the {listOf(PREDICTED_EVENTS, "and")} also
              get predicted times. Hurdles and the 3200m don&apos;t have predictions yet, and field events aren&apos;t in Gressen yet.
            </p>
          </div>
          <div className="front-trends">
            <Trend title="Improving" trend="improving" rows={sample.improving as unknown as TrendRow[]} />
            <Trend title="Flat" trend="flat" rows={sample.flat as unknown as TrendRow[]} />
            <Trend title="Declining" trend="declining" rows={sample.declining as unknown as TrendRow[]} />
          </div>
        </section>

        <section className="front-split">
          <div className="front-words">
            <h2>Find where an athlete can improve</h2>
            <p>
              Each event is measured against what the athlete&apos;s other events point to. When one is well behind, Gressen
              flags it, whether that athlete is your fastest or your newest. What to do about it stays your call.
            </p>
          </div>
          <div>
            <OpportunityPanel name={sample.gap.name} profile={sample.gap.profile as unknown as Profile} />
          </div>
        </section>

        <section className="front-split">
          <div className="front-words">
            <h2>Plan a meet around predicted times</h2>
            <p>
              Rank the team in every event, and fill relays with the fastest four. Who runs is your call.
            </p>
          </div>
          <div className="panel">
            <h3 className="part" style={{ margin: "0 0 4px" }}>{entries.meet}: Boys {eventName(entries.event)}</h3>
            <table>
              <thead><tr><th>Athlete</th><th className="num">Predicted</th><th className="num hide-mobile">Likely Range</th><th className="num">Season Best</th></tr></thead>
              <tbody>
                {entries.rows.map((r) => (
                  <tr key={r.name}>
                    <td className="lead">{r.name}</td>
                    <td className="num"><b>{fmtTime(r.predicted)}</b></td>
                    <td className="num range hide-mobile">{fmtTime(r.range_low)}–{fmtTime(r.range_high)}</td>
                    <td className="num">{fmtTime(r.season_best)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="panel front-chart">
          <div className="front-chart-head">
            <h2>Predicted. <span className="nowrap">Then raced.</span></h2>
            <span className="muted small">{sample.chart.name}, {eventName(chart.event)}. Faster is higher.</span>
          </div>
          <RaceChart ev={chart} idle={0} />
          <p className="muted small" style={{ margin: "8px 0 0" }}>
            The gray bar is the likely range going into the race, and the dot is what the athlete ran. Some races land outside it.
            The word under each season says which way its last few races went.
          </p>
        </section>

        <section className="front-data" id="accuracy">
          <h2>Built on about {about(DATA.results)} race results</h2>
          <p className="front-lede">
            Gressen learned from and was tested on {n(DATA.highSchoolResults)} results from {DATA.highSchoolTeams} high school
            teams and {n(DATA.collegeResults)} from college club runners, about {about(DATA.athletes)} athletes in all, with no
            names attached.
          </p>
          <div className="front-data-grid">
            <div>
              <Figure value={n(DATA.checked)} label="Races Checked">High school races, each predicted from earlier results only, then compared with the time that was run.</Figure>
              <Figure value={`${DATA.avgMissPct}%`} label="Average Miss">Faster or slower than predicted. That&apos;s about 1.2 seconds in a <span className="nowrap">55-second</span> 400m.</Figure>
              <Figure value={`${DATA.inRangePct}%`} label="Inside the Likely Range">The range is set so about 80% of races should land inside it.</Figure>
            </div>
            <div>
              <h3 className="part" style={{ marginTop: 0 }}>Average Miss: Gressen vs. Season Best</h3>
              <table>
                <thead><tr><th>Event</th><th className="num">Races</th><th className="num">Gressen</th><th className="num">Season Best</th></tr></thead>
                <tbody>
                  {VERSUS.map((v) => (
                    <tr key={v.event}>
                      <td><b>{v.event}</b></td>
                      <td className="num">{n(v.races)}</td>
                      <td className="num"><b>{v.app.toFixed(2)} s</b></td>
                      <td className="num">{v.best.toFixed(2)} s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="muted small">
                The Season Best column is how far off you&apos;d be by expecting every athlete to repeat theirs. These are races where
                the athlete had already run the event that season. First races of a season are harder: they miss by
                3.2% on average. Gressen was tuned on these same teams; tested on teams left out, the 800m and 1600m missed by 3.37
                and 6.12 seconds and the sprints by the same as shown.
              </p>
            </div>
          </div>
          <h3 className="part">The work isn&apos;t finished</h3>
          <p className="front-lede">
            Gressen learns every night from the races and workouts teams log, and keeps a change only if it passes an
            accuracy check.
          </p>
        </section>

        <section>
          <h2>Made to fit your team</h2>
          <div className="front-facts">
          <div>
            <h3 className="part">Your coaching stays yours</h3>
            <p>Gressen doesn&apos;t write workouts or pick your lineup. Its times are estimates, never a limit on an athlete.</p>
          </div>
          <div>
            <h3 className="part">Your numbers count too</h3>
            <p>Add your own conversion formulas and predictions, and see how they do against Gressen over a season.</p>
          </div>
          <div>
            <h3 className="part">Workouts are optional</h3>
            <p>
              Predictions work from races alone. In our founder&apos;s own 400m testing with an earlier version, adding workouts
              made predictions more accurate.
            </p>
          </div>
          </div>
        </section>

        <section>
          <h2>Your team&apos;s data</h2>
          <div className="front-facts">
          <div>
            <h3 className="part">Who can see it</h3>
            <p>
              Only your team&apos;s coaches can log in to see your athletes. Other teams can&apos;t. If you share an athlete&apos;s
              report, anyone with its link can open it until it expires or you turn it off.
            </p>
          </div>
          <div>
            <h3 className="part">Download or delete it</h3>
            <p>
              A head coach can download the team&apos;s data as spreadsheets or delete the team at any time. What Gressen already
              learned from the team stays, as combined totals with no names.
            </p>
          </div>
          <div>
            <h3 className="part">How Gressen learns from it</h3>
            <p>
              Your races and workouts help improve everyone&apos;s predictions, without names.
              {!info?.terms_version && " This is on by default, and a head coach can turn it off in Team Settings."}
            </p>
          </div>
          </div>
        </section>

        <section className="front-end">
          <div>
            <h2>Look around before you sign up</h2>
            <p>
              The demo is the full app. {offer?.full ? "Every founding spot is taken, but you can join the waitlist." : price}
              {info && !offer && ` Those spots aren't open yet${info.invite_required ? ", and sign-up is by invite code for now" : ""}.`}
            </p>
          </div>
          <div className="front-end-actions">
            <DemoButton>Try the Demo Team</DemoButton>
            <Link href={offer ? "/join" : "/login?signup"} className="front-second">{!offer ? "Set Up Your Team" : offer.full ? "Join the Waitlist" : "Request a Spot"}</Link>
          </div>
        </section>
      </main>

      <footer className="front-foot muted small">
        Athletes shown here are made up. College club results: {" "}
        <a href="https://zenodo.org/records/17917357">National Running Club Database</a> (Karr, Darden and Pell, 2026),{" "}
        <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
        {info?.terms_version && <> <TermsLinks /></>}
      </footer>
      <div className="front-sign"><div><Wordmark decorative /></div></div>
    </div>
  );
}
