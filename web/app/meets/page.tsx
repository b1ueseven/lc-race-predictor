"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { LoadError } from "@/components/LoadError";
import CalendarNotice from "@/components/CalendarNotice";
import { PageTop } from "@/components/PageTop";
import Shell from "@/components/Shell";
import { blankMeet, MeetFields, MeetForm } from "@/components/MeetFields";
import { api, MeetSummary } from "@/lib/api";
import { today, usDate, venueForDate } from "@/lib/format";

function MeetList({ meets }: { meets: MeetSummary[] }) {
  return (
    <ul className="cards">
      {meets.map((m) => (
        <li key={m.id}>
          <Link prefetch={false} href={`/meets/${m.id}`} className="card row between">
            <span>
              <b>{m.name}</b>
              {m.championship && <span className="badge" style={{ marginLeft: 8 }}>Championship</span>}
              <div className="small muted">{usDate(m.date)} · {m.venue === "indoor" ? "Indoor" : "Outdoor"}</div>
            </span>
            <span className="small muted nowrap">
              {[m.entries > 0 && `${m.entries} ${m.entries === 1 ? "Entry" : "Entries"}`, m.relays > 0 && `${m.relays} ${m.relays === 1 ? "Relay" : "Relays"}`].filter(Boolean).join(" · ") || "No Entries Yet"}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** Track meets from December to February are usually indoors. */
const trackFor = (date: string) => (venueForDate(date) === "indoor" || date.slice(5, 7) === "12" ? "indoor" : "outdoor");

function MeetsPage() {
  const router = useRouter();
  const [data, setData] = useState<{ today: string; meets: MeetSummary[] } | null>(null);
  const [f, setF] = useState<MeetForm>(() => ({ ...blankMeet, date: today(), venue: trackFor(today()) }));
  const [trackPicked, setTrackPicked] = useState(false);
  function change(next: MeetForm) {
    if (next.venue !== f.venue) setTrackPicked(true);
    else if (next.date && next.date !== f.date && !trackPicked) next = { ...next, venue: trackFor(next.date) };
    setF(next);
  }
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  useEffect(() => { api<{ today: string; meets: MeetSummary[] }>("/meets").then(setData).catch((e) => setLoadError(e.message)); }, []);

  async function add(e: React.FormEvent) {
    e.preventDefault(); setError("");
    try {
      const m = await api<MeetSummary>("/meets", { method: "POST", json: { ...f, notes: f.notes || null } });
      router.push(`/meets/${m.id}`);
    } catch (err) { setError((err as Error).message); }
  }

  const t = data?.today ?? today();
  const upcoming = (data?.meets ?? []).filter((m) => m.date >= t).reverse();
  const past = (data?.meets ?? []).filter((m) => m.date < t);
  return (
    <div className="stack">
      <PageTop title="Meets" sub="Enter athletes to see each one&apos;s predicted time, and build relays from the fastest legs.">
        <Link href="/meets/import"><button type="button" className="secondary">Import Meets</button></Link>
      </PageTop>
      <CalendarNotice showProblem />
      <div className="grid2">
        <div className="stack">
          <div className="panel">
            <h2>Upcoming</h2>
            {loadError ? <LoadError error={loadError} /> : !data ? <p className="muted">Loading…</p> : upcoming.length ? <MeetList meets={upcoming} /> : <p className="muted">No upcoming meets yet. Add one to start planning.</p>}
          </div>
          {past.length > 0 && (
            <div className="panel">
              <h2>Past Meets</h2>
              <MeetList meets={past} />
            </div>
          )}
        </div>
        <form className="panel" onSubmit={add}>
          <h2>Add a Meet</h2>
          <MeetFields f={f} setF={change} />
          <div className="row" style={{ marginTop: 12 }}><button>Add Meet</button></div>
          {error && <p className="err">{error}</p>}
          <p className="muted small" style={{ marginBottom: 0 }}>
            A championship meet uses Championship/Tapered predictions where Gressen has them (100m, 200m, 400m).
          </p>
        </form>
      </div>
    </div>
  );
}

export default function Page() {
  return <Shell><MeetsPage /></Shell>;
}
