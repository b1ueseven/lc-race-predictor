/** Event group choices. The groups and the automatic rule are in server/coach_api/groups.py. */
export const EVENT_GROUPS = ["Sprints", "Mid Distance", "Distance", "Hurdles"];

export function groupLabel(a: { event_group: string | null; event_group_2: string | null }) {
  return [a.event_group, a.event_group_2].filter(Boolean).join(" / ");
}

/** Event Group and Second Group fields. An empty group means automatic: it follows the athlete's races. */
export function GroupFields({ group, second, auto, onChange }: {
  group: string; second: string; auto?: string | null; onChange: (group: string, second: string) => void;
}) {
  // Something typed before groups were a list, such as Throws, stays available.
  const options = group && !EVENT_GROUPS.includes(group) ? [...EVENT_GROUPS, group] : EVENT_GROUPS;
  const first = group || auto;
  return (
    <>
      <label className="wide">Event Group
        <select value={group} onChange={(e) => onChange(e.target.value, second === (e.target.value || auto) ? "" : second)}>
          <option value="">{auto ? `Automatic (${auto})` : "Automatic"}</option>
          {options.map((g) => <option key={g}>{g}</option>)}
        </select>
      </label>
      <label>Second Group
        <select value={second} onChange={(e) => onChange(group, e.target.value)}>
          <option value="">None</option>
          {EVENT_GROUPS.filter((g) => g !== first).map((g) => <option key={g}>{g}</option>)}
        </select>
      </label>
    </>
  );
}
