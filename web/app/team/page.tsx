"use client";

import { useEffect, useState } from "react";
import Shell, { useMe } from "@/components/Shell";
import { api } from "@/lib/api";

type CoachRow = { id: number; name: string; email: string; role: string };

function TeamPage() {
  const me = useMe();
  const [coaches, setCoaches] = useState<CoachRow[]>([]);
  const [f, setF] = useState({ name: "", email: "", password: "", role: "assistant" });
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const load = () => api<CoachRow[]>("/auth/coaches").then(setCoaches);
  useEffect(() => { load(); }, []);
  const isHead = me?.role === "head";
  const [share, setShare] = useState(me?.share_for_models ?? true);
  async function toggleShare(value: boolean) {
    const r = await api<{ share_for_models: boolean }>("/auth/team", { method: "PATCH", json: { share_for_models: value } });
    setShare(r.share_for_models);
  }

  async function add(e: React.FormEvent) {
    e.preventDefault(); setError(""); setMsg("");
    try {
      await api("/auth/coaches", { method: "POST", json: f });
      setMsg(`Added ${f.name}. Share the temporary password with them directly.`);
      setF({ name: "", email: "", password: "", role: "assistant" });
      load();
    } catch (err) { setError((err as Error).message); }
  }
  async function remove(c: CoachRow) {
    if (!window.confirm(`Remove ${c.name} from the team?`)) return;
    await api(`/auth/coaches/${c.id}`, { method: "DELETE" });
    load();
  }

  return (
    <div className="stack">
      <h1>Coaches</h1>
      <div className="panel">
        <div className="table-scroll"><table>
          <thead><tr><th>Name</th><th>Email</th><th>Role</th><th></th></tr></thead>
          <tbody>
            {coaches.map((c) => (
              <tr key={c.id}><td>{c.name}</td><td>{c.email}</td><td>{c.role === "head" ? "Head coach" : "Assistant"}</td>
                <td>{isHead && c.id !== me?.coach_id && <button className="link small" onClick={() => remove(c)}>Remove</button>}</td></tr>
            ))}
          </tbody>
        </table></div>
      </div>
      {isHead && (
        <form className="panel" onSubmit={add}>
          <h2>Add a coach</h2>
          <div className="form">
            <label>Name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required /></label>
            <label>Email<input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required /></label>
            <label>Temporary password<input value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} minLength={10} required /></label>
            <label>Role<select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="assistant">Assistant</option><option value="head">Head coach</option></select></label>
            <button>Add coach</button>
          </div>
          {msg && <p className="ok">{msg}</p>}
          {error && <p className="err">{error}</p>}
        </form>
      )}
      <div className="panel small muted">
        <b>Student privacy.</b> Only coaches on this team can see its roster and athletes. Athletes don&apos;t log in. The app stores name,
        Boys/Girls, grad year, event group and the marks you log; no birthdates, contact details or school IDs are needed. Each athlete&apos;s
        page has &ldquo;Download all data&rdquo; and &ldquo;Delete athlete&rdquo; for family requests.
        <p style={{ marginBottom: 0 }}>
          <b>Better models for everyone.</b> Every team&apos;s marks and workouts, with names, IDs, meets and team removed, are pooled to
          refine the prediction models. Other teams never see your roster or your athletes.
          {isHead && me && (
            <label className="check" style={{ marginTop: 8 }}>
              <input type="checkbox" checked={share} onChange={(e) => toggleShare(e.target.checked)} />
              Include this team&apos;s data (without names) in model training
            </label>
          )}
        </p>
      </div>
    </div>
  );
}

export default function Page() {
  return <Shell><TeamPage /></Shell>;
}
