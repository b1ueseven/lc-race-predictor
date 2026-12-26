import type { Basis } from "./api";

/** "today", "12 days ago", "about 7 months ago". */
export function daysAgo(days: number): string {
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  return days <= 60 ? `${days} days ago` : `about ${Math.round(days / 30.4)} months ago`;
}

/** What a prediction rests on: "Based on 5 races, the last one 12 days ago". */
export function basisText({ races, own_event, days, estimated }: Basis): string {
  const count = `${races} ${races === 1 ? "race" : "races"}${own_event ? "" : races === 1 ? " in another event" : " in other events"}`;
  const when = `${daysAgo(days)}${estimated ? " (estimated date)" : ""}`;
  const text = `Based on ${count}, ${races === 1 ? "" : "the last one "}${when}`;
  return own_event && races === 1 ? `${text}. Less certain until there's another` : text;
}
