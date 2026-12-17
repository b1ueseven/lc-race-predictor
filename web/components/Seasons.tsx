"use client";

import { useState } from "react";
import { api, TeamSeasons } from "@/lib/api";

const KIND_ORDER: Record<string, number> = { xc: 0, indoor: 1, outdoor: 2 };

// The team's current season (used by the roster, athlete pages and formulas), and adding one ahead of time.
export function SeasonBar({ data, onChange }: { data: TeamSeasons; onChange: (d: TeamSeasons) => void }) {
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");
  const auto = data.seasons.find((s) => s.id === data.automatic_season_id);
  const years = Array.from(new Set(data.can_add.map((c) => c.year))).sort((a, b) => b - a);
  const [pick, setPick] = useState(() => {
    const first = [...data.can_add].sort((a, b) => a.start_date.localeCompare(b.start_date))
      .find((c) => c.start_date > (auto?.start_date ?? ""));
    return first ? `${first.kind}:${first.year}` : data.can_add[0] ? `${data.can_add[0].kind}:${data.can_add[0].year}` : "";
  });

  async function choose(value: string) {
    setError("");
    try {
      onChange(await api<TeamSeasons>("/seasons/current", { method: "PUT", json: { season_id: value === "auto" ? null : Number(value) } }));
    } catch (e) { setError((e as Error).message); }
  }

  async function add(makeCurrent: boolean) {
    const [kind, year] = pick.split(":");
    setError("");
    try {
      await api("/seasons", { method: "POST", json: { kind, year: Number(year), make_current: makeCurrent } });
      onChange(await api<TeamSeasons>("/seasons"));
      setAdding(false);
    } catch (e) { setError((e as Error).message); }
  }

  return (
    <div className="season-bar">
      <label className="inline">Season
        <select value={data.automatic ? "auto" : String(data.current_season_id)} onChange={(e) => choose(e.target.value)}>
          <option value="auto">Automatic: {auto?.label ?? "by today's date"}</option>
          {data.seasons.map((s) => (
            <option key={s.id} value={s.id}>{s.label}{s.races ? ` (${s.races} races)` : ""}</option>
          ))}
        </select>
      </label>
      <button className="secondary" type="button" onClick={() => setAdding(!adding)}>{adding ? "Cancel" : "Add season"}</button>
      {adding && (
        <div className="row">
          <select value={pick} onChange={(e) => setPick(e.target.value)} aria-label="Season to add">
            {years.map((y) => (
              <optgroup key={y} label={`${y}-${String(y + 1).slice(-2)} school year`}>
                {data.can_add.filter((c) => c.year === y).sort((a, b) => KIND_ORDER[a.kind] - KIND_ORDER[b.kind])
                  .map((c) => <option key={`${c.kind}:${c.year}`} value={`${c.kind}:${c.year}`}>{c.label}</option>)}
              </optgroup>
            ))}
          </select>
          <button type="button" onClick={() => add(true)} disabled={!pick}>Add and Make Current</button>
          <button type="button" className="secondary" onClick={() => add(false)} disabled={!pick}>Just Add</button>
        </div>
      )}
      {error && <div className="err">{error}</div>}
    </div>
  );
}
