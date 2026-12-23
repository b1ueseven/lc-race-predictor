"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { api, CalendarPreview, CalendarRow, SavedCalendar } from "@/lib/api";
import { longDate, usDate } from "@/lib/format";

type Choice = "add" | "link" | "skip";
type Row = CalendarRow & { choice: Choice };

const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const dates = (r: CalendarRow) => usDate(r.date) + (r.end_date ? ` to ${usDate(r.end_date)}` : "");

/** A meet that isn't in the app yet: tick to add it, and check its track and type. */
function NewRow({ r, set }: { r: Row; set: (r: Row) => void }) {
  const on = r.choice === "add";
  return (
    <li className="import-row">
      <label className="check import-row-main">
        <input type="checkbox" checked={on} onChange={() => set({ ...r, choice: on ? "skip" : "add" })} />
        <span>
          <b>{r.name}</b>
          <span className="small muted import-row-sub">{[dates(r), r.location, r.note].filter(Boolean).join(" · ")}</span>
        </span>
      </label>
      {on && (
        <span className="row">
          <select aria-label={`Track for ${r.name}`} value={r.venue} onChange={(e) => set({ ...r, venue: e.target.value as Row["venue"] })}>
            <option value="outdoor">Outdoor</option><option value="indoor">Indoor</option>
          </select>
          <label className="check small">
            <input type="checkbox" checked={r.championship} onChange={(e) => set({ ...r, championship: e.target.checked })} />Championship
          </label>
        </span>
      )}
    </li>
  );
}

/** A meet that looks like one already in the app, with what would change. */
function KnownRow({ r, set }: { r: Row; set: (r: Row) => void }) {
  const meet = r.meet!;
  const moves = r.changes.date ? `Moves from ${usDate(meet.date)} to ${usDate(r.changes.date)}` : null;
  const renames = r.changes.name ? `Renamed to ${r.changes.name}` : null;
  const same = !r.sure && !moves ? `On the calendar as ${r.name}, ${usDate(r.date)}` : null;
  return (
    <li className="import-row">
      <span className="import-row-main">
        <Link href={`/meets/${meet.id}`}><b>{meet.name}</b></Link>
        <span className="small muted import-row-sub">{[same, moves, renames, r.note].filter(Boolean).join(" · ")}</span>
      </span>
      {(moves || renames || same) && (
        <select aria-label={`What to do with ${r.name}`} value={r.choice} onChange={(e) => set({ ...r, choice: e.target.value as Choice })}>
          <option value="link">{moves || renames ? "Update This Meet" : "Same Meet"}</option>
          {!r.sure && <option value="add">Add as a New Meet</option>}
          <option value="skip">Leave It Alone</option>
        </select>
      )}
    </li>
  );
}

function ImportMeets() {
  const [saved, setSaved] = useState<SavedCalendar | null>(null);
  const [text, setText] = useState("");
  const [fileKey, setFileKey] = useState(0);
  const [preview, setPreview] = useState<CalendarPreview | null>(null);
  const [rows, setRows] = useState<Row[]>([]);
  const [done, setDone] = useState<{ added: number; updated: number } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const check = useCallback(async (body: { text?: string; saved?: boolean }) => {
    setBusy(true); setError(""); setDone(null); setPreview(null);
    try {
      const p = await api<CalendarPreview>("/calendar/preview", { method: "POST", json: body });
      setPreview(p);
      setRows(p.rows.map((r) => ({ ...r, choice: r.suggested })));
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }, []);

  // With a link saved, opening this page checks it, so an update is one press of the button on Meets.
  useEffect(() => {
    api<SavedCalendar>("/calendar").then((s) => { setSaved(s); if (s.url) check({ saved: true }); })
      .catch((err) => setError((err as Error).message));
  }, [check]);

  async function pickFile(file: File | undefined) {
    if (!file) return;
    if (file.size > 2_000_000) { setError("That file is too large to be a team calendar."); return; }
    setText("");
    check({ text: await file.text() });
  }

  async function save() {
    setBusy(true); setError("");
    try {
      const picked = rows.filter((r) => r.choice !== "skip").map((r) => ({
        action: r.choice, name: r.name, date: r.date, end_date: r.end_date, location: r.location, uid: r.uid,
        venue: r.venue, championship: r.championship, meet_id: r.choice === "link" ? r.meet!.id : null,
      }));
      const out = await api<SavedCalendar & { added: number; updated: number }>("/calendar/commit",
        { method: "POST", json: { rows: picked, url: preview?.url ?? null, seen: rows.map((r) => r.key) } });
      setDone(out); setSaved({ url: out.url, imported_at: out.imported_at });
      setPreview(null); setText(""); setFileKey((k) => k + 1);
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  async function forget() {
    setError("");
    try {
      await api("/calendar", { method: "DELETE" });
      setSaved({ url: null, imported_at: null }); setPreview(null);
    } catch (err) { setError((err as Error).message); }
  }

  const list = rows.map((r, i) => ({ r, set: (next: Row) => setRows((all) => all.map((x, j) => (j === i ? next : x))) }));
  const fresh = list.filter(({ r }) => !r.meet && r.suggested === "add");
  const left = list.filter(({ r }) => !r.meet && r.suggested === "skip");
  const review = list.filter(({ r }) => r.meet && (!r.sure || r.note || Object.keys(r.changes).length > 0));
  const settled = rows.filter((r) => r.meet).length - review.length;
  const adding = rows.filter((r) => r.choice === "add").length;
  const updating = rows.filter((r) => r.choice === "link" && Object.keys(r.changes).length > 0).length;
  const linking = review.some(({ r }) => r.choice === "link" && !r.sure);
  const newLink = Boolean(preview?.url && preview.url !== saved?.url);
  const action = [adding && `Add ${count(adding, "Meet")}`, updating && `Update ${count(updating, "Meet")}`].filter(Boolean).join(", ")
    || (newLink ? "Save Link" : "Save");

  return (
    <div className="stack">
      <div>
        <div className="small"><Link href="/meets">← Meets</Link></div>
        <h1>Import Meets</h1>
        <p className="muted small" style={{ margin: 0 }}>Bring in your meets and dates from your Athletic.net team calendar.</p>
      </div>

      {saved?.url && (
        <div className="panel row between">
          <span>
            <b>Calendar Link Saved</b>
            <span className="small muted import-row-sub">{new URL(saved.url).hostname}{saved.imported_at && ` · Last imported ${longDate(saved.imported_at)}`} · Checked every Tuesday at 5 PM Pacific</span>
          </span>
          <span className="row">
            <button onClick={() => check({ saved: true })} disabled={busy}>{busy ? "Checking…" : "Check for Changes"}</button>
            <button className="secondary" onClick={forget} disabled={busy}>Remove Link</button>
          </span>
        </div>
      )}

      {done && (
        <div className="panel">
          <p className="ok" style={{ margin: 0 }}>
            {done.added || done.updated ? `${count(done.added, "meet")} added, ${done.updated} updated.` : "Saved. No meets needed changing."}{" "}
            <Link href="/meets">See Meets</Link>
          </p>
        </div>
      )}
      {error && <p className="err" role="alert" style={{ margin: 0 }}>{error}</p>}

      {preview && (
        <div className="panel stack" style={{ gap: 14 }}>
          {fresh.length > 0 && (
            <div>
              <h2>New Meets</h2>
              <ul className="cards">{fresh.map(({ r, set }, i) => <NewRow key={i} r={r} set={set} />)}</ul>
            </div>
          )}
          {review.length > 0 && (
            <div>
              <h2>Already in the App</h2>
              <ul className="cards">{review.map(({ r, set }, i) => <KnownRow key={i} r={r} set={set} />)}</ul>
            </div>
          )}
          {settled > 0 && <p className="muted small" style={{ margin: 0 }}>{count(settled, "meet")} already in the app with nothing to change.</p>}
          {fresh.length + review.length + settled === 0 && <p className="muted" style={{ margin: 0 }}>No upcoming track meets on this calendar yet.</p>}
          {left.length > 0 && (
            <details>
              <summary>Left Out ({left.length})</summary>
              <p className="muted small" style={{ margin: "6px 0 0" }}>Past meets, cross country and events that don&apos;t look like meets. Tick any you want.</p>
              <ul className="cards">{left.map(({ r, set }, i) => <NewRow key={i} r={r} set={set} />)}</ul>
            </details>
          )}
          {preview.older > 0 && <p className="muted small" style={{ margin: 0 }}>{count(preview.older, "event")} from earlier school years not shown.</p>}
          {(adding > 0 || updating > 0 || linking || newLink) && (
            <div className="row">
              <button onClick={save} disabled={busy}>{busy ? "Saving…" : action}</button>
              <span className="muted small">Entries, relays and notes on your meets are never changed.</span>
            </div>
          )}
        </div>
      )}

      <form className="panel stack" style={{ gap: 12 }} onSubmit={(e) => { e.preventDefault(); check({ text }); }}>
        <h2 style={{ margin: 0 }}>{saved?.url ? "Use Another Calendar" : "Add Your Calendar"}</h2>
        <ol style={{ margin: 0, paddingLeft: 20, lineHeight: 1.6 }}>
          <li>Open your <strong>team page</strong> on Athletic.net and choose the season.</li>
          <li>Click the <strong>Electronic Calendar Options</strong> icon by the calendar.</li>
          <li>
            <strong>Don&apos;t click</strong> Subscribe to calendar, because that opens your computer&apos;s calendar app. <strong>Right-click</strong> it
            (press and hold on a phone), choose <strong>Copy Link</strong> or <strong>Copy Link Address</strong>, and paste it below. It may start with webcal://, which is fine.
          </li>
          <li>No copy option? Click <strong>Download calendar</strong> instead and choose that file below.</li>
        </ol>
        <label>Calendar Link or Copied Schedule
          <textarea rows={5} value={text} onChange={(e) => setText(e.target.value)} style={{ width: "100%" }}
            placeholder={"webcal://…\n\nor\n\nMar 14\tLeague Meet\tMead HS"} />
        </label>
        <div className="row">
          <button disabled={busy || !text.trim()}>{busy ? "Checking…" : "Check Meets"}</button>
          <label className="small" style={{ minWidth: 0, maxWidth: "100%" }}>Or choose a calendar file{" "}
            <input key={fileKey} type="file" style={{ maxWidth: "100%" }} accept=".ics,.txt,text/calendar,text/plain" onChange={(e) => pickFile(e.target.files?.[0])} />
          </label>
        </div>
        <p className="muted small" style={{ margin: 0 }}>You see every meet before anything is saved. A saved link is checked for changes every Tuesday at 5 PM Pacific. You approve any change before it&apos;s made.</p>
      </form>
    </div>
  );
}

export default function Page() {
  return <Shell><ImportMeets /></Shell>;
}
