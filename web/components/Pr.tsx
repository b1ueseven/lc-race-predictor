import { Est } from "@/components/EstDate";
import { StandingPr } from "@/lib/api";
import { eventName, fmtTime, usDate, windClass } from "@/lib/format";

/** Time taken off the old PR: "0.42", or "1:05.20" for a big drop in a long race. */
export const prGain = fmtTime;

/** The solid green PR mark. past: it was a PR when it was run, but has been beaten since (softer). */
export function PrBadge({ past = false, pop = false }: { past?: boolean; pop?: boolean }) {
  return past
    ? <span className="badge pr sb" title="A PR at the time, beaten since">PR</span>
    : <span className={`badge new-pr sb${pop ? " pop" : ""}`}>PR</span>;
}

export function PrCount({ n }: { n: number }) {
  return n > 0 ? <span className="badge new-pr sb">{n} {n === 1 ? "PR" : "PRs"}</span> : null;
}

/** Top of the athlete page: PRs from the last 30 days that still stand. */
export function NewPrs({ prs }: { prs: StandingPr[] }) {
  return (
    <section className="panel new-prs" aria-label="New PRs">
      <ul>
        {prs.map((p) => (
          <li key={p.id}>
            <span className="new-pr-event">{eventName(p.event)}</span> <span className="badge new-pr">New PR</span>
            <span className={`new-pr-time ${windClass(p.wind) ?? ""}`}>{fmtTime(p.mark)}{p.hand_timed && " h"}</span>
            <span className="new-pr-sub small">
              <b className="good-text">{prGain(p.improvement)} faster</b> <span className="muted">than {fmtTime(p.previous)} · {[p.meet, usDate(p.date)].filter(Boolean).join(" · ")}<Est when={p.estimated} /></span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
