// The one-page athlete report: shown to coaches (preview, print, PDF) and on share links.
// It only ever renders what the server put in the report, so a share link can't show more
// than the coach chose.

import { Wordmark } from "@/components/Brand";
import { Report } from "@/lib/api";
import { fmtTime, listOf, longDate, windClass } from "@/lib/format";

function mark(t: number, hand: boolean) {
  return `${fmtTime(t)}${hand ? "h" : ""}`;
}

const BEHIND: Record<string, string> = { longer: "longer", shorter: "shorter" };

export function AthleteReport({ r }: { r: Report }) {
  const a = r.athlete;
  const meta = [a.sex, a.grad_year ? `Class of ${a.grad_year}` : null, a.event_group].filter(Boolean).join(" · ");
  const first = a.name.split(" ")[0];
  const showMeets = r.options.meets && r.personal_records.some((p) => p.meet);
  return (
    <article className="report">
      <header className="report-head">
        <div>
          <div className="report-team">{r.team}</div>
          <h1>{a.name}</h1>
          {meta && <div className="report-meta">{meta}</div>}
        </div>
        <div className="report-stamp">
          <div className="report-kicker">Athlete Report</div>
          <div>As of {longDate(r.as_of)}</div>
          {r.races > 0 && r.first_race && <div className="report-dim">{r.races} {r.races === 1 ? "race" : "races"} since {longDate(r.first_race).replace(/^\w+ \d+, /, "")}</div>}
        </div>
      </header>

      {r.personal_records.length === 0 ? (
        <p className="report-dim">No races logged yet.</p>
      ) : (
        <section>
          <h2>Personal Records</h2>
          <table className="report-table">
            <thead><tr><th>Event</th><th className="num">Time</th><th>Date</th>{showMeets && <th>Meet</th>}</tr></thead>
            <tbody>
              {r.personal_records.map((p) => (
                <tr key={p.event}>
                  <td><b>{p.label}</b>{p.indoor && <span className="report-dim"> (Indoor)</span>}</td>
                  <td className="num"><b className={windClass(p.wind)}>{mark(p.mark, p.hand_timed)}</b>{p.wind !== null && <span className="report-dim"> ({p.wind > 0 ? "+" : ""}{p.wind})</span>}</td>
                  <td className="nowrap">{longDate(p.date)}{p.estimated && <span className="report-dim"> (est.)</span>}</td>
                  {showMeets && <td>{p.meet ?? ""}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {r.season_bests.length > 0 && (
        <section>
          <h2>Season Bests</h2>
          <div className="report-seasons">
            {r.season_bests.map((s) => (
              <div key={s.season} className="report-season">
                <div className="report-season-name">{s.season}<span className="report-dim"> · {s.races} {s.races === 1 ? "race" : "races"}</span></div>
                <div className="report-chips">
                  {s.bests.map((b) => (
                    <span key={b.event} className="report-chip"><span className="report-dim">{b.label.replace(" Cross Country", " XC")}</span> <span className={windClass(b.wind)}>{mark(b.mark, b.hand_timed)}</span></span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {r.projections && r.projections.length > 0 && (
        <section>
          <h2>Predicted Times</h2>
          <table className="report-table">
            <thead><tr><th>Event</th><th className="num">Today</th><th className="num">Likely Range</th><th className="num">Championship/<wbr />Tapered</th></tr></thead>
            <tbody>
              {r.projections.map((p) => (
                <tr key={p.event}>
                  <td><b>{p.label}</b></td>
                  <td className="num"><b>{fmtTime(p.prediction)}</b></td>
                  <td className="num nowrap">{fmtTime(p.range_low)}–{fmtTime(p.range_high)}</td>
                  <td className="num">{p.tapered ? fmtTime(p.tapered) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="report-fine">
            These are estimates from {first}&apos;s races in the past year, not a limit on what {first} can run, and coaches decide entries and
            relays, not these times. About 80% of real races landed inside the likely range when these predictions were tested.
            Championship assumes a rested, peaked race, and how much that helps is an estimate too.
            {r.unpredicted.length > 0 && <> There are no predictions yet for the {listOf(r.unpredicted)}.</>}
          </p>
        </section>
      )}

      {r.opportunity && (
        <section>
          <h2>Furthest Behind Other Events</h2>
          <p className="report-callout">
            <b>{r.opportunity.limiter}.</b>{" "}
            {r.opportunity.event
              ? <>The {r.opportunity.event} is the furthest behind what {first}&apos;s {BEHIND[r.opportunity.behind ?? ""] ?? "other"} events suggest.</>
              : <>{first}&apos;s events line up with each other.</>}
            {" "}This compares marks today. It isn&apos;t a limit, and it doesn&apos;t forecast which event will improve most.
          </p>
        </section>
      )}

      {r.note && (
        <section>
          <h2>From the Coach</h2>
          <p className="report-note">{r.note}</p>
        </section>
      )}

      <footer className="report-foot">
        <span>Shared by the {r.team} coaching staff.</span>
        {r.expires_at && <span>This link works until {longDate(r.expires_at)}.</span>}
        <a className="report-made" href="/welcome">Made with <Wordmark /></a>
      </footer>
    </article>
  );
}
