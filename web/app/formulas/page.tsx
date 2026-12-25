"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { LoadError } from "@/components/LoadError";
import { HowItWorks } from "@/components/HowItWorks";
import { PageTop } from "@/components/PageTop";
import Shell from "@/components/Shell";
import { api, Formula, Meta } from "@/lib/api";
import { eventName, fmtTime, parseTime } from "@/lib/format";

const WHICH: Record<string, string> = { season_best: "Season Best", pr: "PR", recent: "Latest Race" };
const blank = { id: 0, name: "", target_event: "400m", source_event: "200m", source_mark: "season_best", multiplier: "1",
  offset: "0", sex: "", active: true, notes: "" };
type FormState = typeof blank;

// "4.5", "-0.3", "+1:02" -> signed seconds
function parseOffset(text: string): number | null {
  const t = text.trim().replace("−", "-");
  if (t === "" || t === "0") return 0;
  const sign = t.startsWith("-") ? -1 : 1;
  const v = parseTime(t.replace(/^[+-]/, ""));
  return v === null ? null : sign * v;
}

function FormulasPage() {
  const [rows, setRows] = useState<Formula[]>([]);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [f, setF] = useState<FormState>(blank);
  const [example, setExample] = useState("23.00");
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const load = () => api<Formula[]>("/formulas").then(setRows).catch((e) => setLoadError(e.message));
  useEffect(() => { load(); api<Meta>("/meta").then(setMeta).catch((e) => setLoadError(e.message)); }, []);

  const mult = Number(f.multiplier);
  const off = parseOffset(f.offset);
  const ex = parseTime(example);
  const preview = ex !== null && off !== null && mult > 0 ? mult * ex + off : null;

  async function save(e: React.FormEvent) {
    e.preventDefault(); setError("");
    if (!(mult > 0)) { setError("Multiply by must be a number above 0, e.g. 2 or 1.05."); return; }
    if (off === null) { setError("Add must be seconds, e.g. 4.5, -0.3 or 1:02."); return; }
    const body = { name: f.name, target_event: f.target_event, source_event: f.source_event, source_mark: f.source_mark,
      multiplier: mult, offset: off, sex: f.sex || null, active: f.active, notes: f.notes || null };
    try {
      await api(f.id ? `/formulas/${f.id}` : "/formulas", { method: f.id ? "PUT" : "POST", json: body });
      setF(blank); load();
    } catch (err) { setError((err as Error).message); }
  }
  function edit(r: Formula) {
    setF({ id: r.id, name: r.name, target_event: r.target_event, source_event: r.source_event, source_mark: r.source_mark,
      multiplier: String(r.multiplier), offset: String(r.offset), sex: r.sex ?? "", active: r.active, notes: r.notes ?? "" });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  async function remove(r: Formula) {
    if (!window.confirm(`Delete "${r.name}"? Its numbers disappear from Track Record and Prediction vs. Result.`)) return;
    await api(`/formulas/${r.id}`, { method: "DELETE" }); load();
  }
  async function toggle(r: Formula) {
    await api(`/formulas/${r.id}`, { method: "PUT", json: { ...r, active: !r.active } }); load();
  }

  const events = meta?.events ?? [];
  return (
    <div className="stack">
      <PageTop title="Coach Formulas" />
      <div>
        <p style={{ margin: 0 }}>
          Your own conversions between events, e.g. <b>400 = 200 season best × 2 + 4.5</b>. See how close each one
          comes for the whole team on <Link href="/track-record">Track Record</Link>, or for one athlete under History &gt; Prediction vs. Result.
        </p>
        <HowItWorks>
          Formulas are shared by every coach on your team and never change Gressen&apos;s predictions. Season best uses races in the
          current season (cross country, indoor or outdoor). PR uses the best race ever logged. Hand times get the usual sprint
          conversion first, the same as in Gressen&apos;s predictions.
        </HowItWorks>
      </div>

      <form className="panel" onSubmit={save}>
        <h2>{f.id ? "Change Formula" : "Add a Formula"}</h2>
        <div className="form">
          <label>Predicts
            <select value={f.target_event} onChange={(e) => setF({ ...f, target_event: e.target.value })}>
              {events.map((ev) => <option key={ev.code} value={ev.code}>{eventName(ev.code)}</option>)}
            </select>
          </label>
          <label>From the Athlete&apos;s
            <select value={f.source_event} onChange={(e) => setF({ ...f, source_event: e.target.value })}>
              {events.map((ev) => <option key={ev.code} value={ev.code}>{eventName(ev.code)}</option>)}
            </select>
          </label>
          <label>Which Mark
            <select value={f.source_mark} onChange={(e) => setF({ ...f, source_mark: e.target.value })}>
              {Object.entries(WHICH).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label>Multiply By<input inputMode="decimal" value={f.multiplier} onChange={(e) => setF({ ...f, multiplier: e.target.value })} /></label>
          <label>Then Add (Seconds)<input value={f.offset} onChange={(e) => setF({ ...f, offset: e.target.value })} placeholder="4.5 or -0.3" /></label>
          <label>Applies To
            <select value={f.sex} onChange={(e) => setF({ ...f, sex: e.target.value })}>
              <option value="">Boys and Girls</option><option value="M">Boys</option><option value="F">Girls</option>
            </select>
          </label>
          <label className="wide">Name (Optional)<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder={`${eventName(f.target_event)} from ${eventName(f.source_event)}`} /></label>
          <label className="wide">Notes (Optional)<input value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></label>
        </div>
        <div className="row" style={{ marginTop: 12 }}>
          <span className="small muted">Check it: a {eventName(f.source_event)} of</span>
          <input style={{ width: 90 }} value={example} onChange={(e) => setExample(e.target.value)} aria-label="Example mark" />
          <span className="small">→ {eventName(f.target_event)} <b>{preview !== null && preview > 0 ? fmtTime(preview) : "–"}</b></span>
        </div>
        <div className="row" style={{ marginTop: 12 }}>
          <button>{f.id ? "Save Changes" : "Add Formula"}</button>
          {f.id ? <button type="button" className="secondary" onClick={() => setF(blank)}>Cancel</button> : null}
        </div>
        {error && <p className="err">{error}</p>}
      </form>

      <div className="panel">
        <h2>Your Team&apos;s Formulas</h2>
        {loadError ? <LoadError error={loadError} /> : rows.length === 0 ? <p className="muted">No formulas yet.</p> : (
          <div className="table-scroll"><table>
            <thead><tr><th>Name</th><th>Formula</th><th className="hide-mobile">Applies To</th><th></th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} style={{ opacity: r.active ? 1 : 0.55 }}>
                  <td><b>{r.name}</b>{!r.active && <span className="badge grey" style={{ marginLeft: 6 }}>Off</span>}{r.notes && <div className="small muted">{r.notes}</div>}</td>
                  <td className="small">{eventName(r.target_event)} = {r.formula}</td>
                  <td className="small hide-mobile">{r.sex === "M" ? "Boys" : r.sex === "F" ? "Girls" : "Boys and Girls"}</td>
                  <td className="nowrap small">
                    <button className="link" onClick={() => edit(r)}>Edit</button>{" · "}
                    <button className="link" onClick={() => toggle(r)}>{r.active ? "Turn Off" : "Turn On"}</button>{" · "}
                    <button className="link" onClick={() => remove(r)}>Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table></div>
        )}
      </div>
    </div>
  );
}

export default function Page() {
  return <Shell><FormulasPage /></Shell>;
}
