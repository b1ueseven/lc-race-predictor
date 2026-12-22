"use client";

export const blankMeet = { name: "", date: "", venue: "outdoor", championship: false, notes: "" };
export type MeetForm = typeof blankMeet;

export function MeetFields({ f, setF }: { f: MeetForm; setF: (f: MeetForm) => void }) {
  return (
    <div className="form">
      <label className="wide">Meet Name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="GSL Meet vs. Mead" required /></label>
      <label>Date<input type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} required /></label>
      <label>Track
        <select value={f.venue} onChange={(e) => setF({ ...f, venue: e.target.value })}>
          <option value="outdoor">Outdoor</option><option value="indoor">Indoor</option>
        </select>
      </label>
      <label className="check" style={{ alignSelf: "center" }}>
        <input type="checkbox" checked={f.championship} onChange={(e) => setF({ ...f, championship: e.target.checked })} style={{ width: "auto" }} />
        Championship Meet
      </label>
      <label className="wide">Notes (Optional)<input value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></label>
    </div>
  );
}
