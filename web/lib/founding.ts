import { useEffect, useState } from "react";
import { api } from "@/lib/api";

/** How a new team gets in right now. founding is set while coaches can request a spot (server/coach_api/founding.py). */
export type SignupInfo = { invite_required: boolean; email_reset: boolean; founding: FoundingOffer | null; terms_version: string | null;
  /** The offer as it stands, whether or not spots are open. */
  planned: Pick<FoundingOffer, "spots" | "free_months">;
};
export type FoundingOffer = { spots: number; free_months: number; full: boolean };

/** What the front page says until the server answers. Same as the server's starting offer (founding.offer). */
export const PLANNED_OFFER = { spots: 10, free_months: 24 };

/** A coach's request. token is set once it's approved: their set-up link. */
export type FoundingRequest = {
  id: number; team_name: string; name: string; email: string; created_at: string; has_account: boolean;
  token: string | null; free_months: number | null; emailed: boolean;
};
export type FoundingView = {
  open: boolean; spots: number; free_months: number; taken: number;
  waiting: FoundingRequest[]; approved: FoundingRequest[];
  teams: { team_id: number; name: string; coach: string | null; started_on: string; free_until: string }[];
};

/** null until it's known (or if it can't load). */
export function useSignupInfo(): SignupInfo | null {
  const [info, setInfo] = useState<SignupInfo | null>(null);
  useEffect(() => { api<SignupInfo>("/auth/signup-info").then(setInfo).catch(() => {}); }, []);
  return info;
}

/** "2 years", "18 months". */
export function freeLength(months: number): string {
  const [n, unit] = months % 12 === 0 ? [months / 12, "year"] : [months, "month"];
  return `${n} ${unit}${n === 1 ? "" : "s"}`;
}
