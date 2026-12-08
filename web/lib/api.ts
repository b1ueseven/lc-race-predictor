// Small client for the coach API (served under /api by next.config.ts).

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function detail(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d) && d.length) {
      return d
        .map((e: { loc?: unknown[]; msg?: string }) => {
          const field = Array.isArray(e.loc) ? e.loc[e.loc.length - 1] : "";
          return `${field ? `${field}: ` : ""}${(e.msg ?? "").replace(/^Value error, /, "")}`;
        })
        .join("; ");
    }
  }
  return fallback;
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...rest } = init;
  const res = await fetch(`/api${path}`, {
    credentials: "same-origin",
    ...rest,
    headers: json !== undefined ? { "Content-Type": "application/json", ...(rest.headers ?? {}) } : rest.headers,
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  const text = await res.text();
  const body = text ? JSON.parse(text) : null;
  if (!res.ok) {
    if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/")) {
      window.location.href = "/login";
    }
    throw new ApiError(res.status, detail(body, `Request failed (${res.status})`));
  }
  return body as T;
}

// ---- types ------------------------------------------------------------------

export type Me = { coach_id: number; name: string; email: string; team_id: number; team_name: string; role: string; share_for_models: boolean };

export type Summary = {
  predictions: Record<string, [number, number, number]>;
  own: string[];
  limiter: string | null;
  biggest_gap: string | null;
} | null;

export type Athlete = {
  id: number;
  code: string | null;
  first_name: string;
  last_name: string;
  name: string;
  sex: "M" | "F";
  grad_year: number | null;
  event_group: string | null;
  active: boolean;
  notes: string | null;
};

export type Prediction = {
  event: string;
  prediction: number;
  range_low: number;
  range_high: number;
  range_coverage: number;
  inputs_used: string[];
  warnings: string[];
  has_own_mark: boolean;
  equivalents: Record<string, number>;
};

export type ProfileRow = { event: string; label: string; mark: number; expected: number; gap: number; spreads: number };

export type Profile = {
  events: ProfileRow[];
  biggest_gap: string | null;
  behind?: string | null;
  limiter: string | null;
  notes: string[];
} | null;

export type Predictions = {
  as_of: string;
  prediction_type: string;
  model_version: string;
  predictions: Prediction[];
  profile: Profile;
  errors: { event: string; message: string }[];
};

export type Mark = {
  id: number;
  date: string;
  event: string;
  mark: number;
  kind: string;
  venue: string;
  hand_timed: boolean;
  wind: number | null;
  meet: string | null;
  round: string | null;
  notes: string | null;
  source: string;
};

export type Workout = {
  id: number;
  date: string;
  workout_type: string;
  description: string | null;
  distance_m: number | null;
  rep_times: number[];
  rest_min: number | null;
  fatigue: number | null;
  timing: string | null;
  notes: string | null;
};

export type TimelineRow = {
  date: string;
  event: string;
  actual: number;
  predicted: number;
  range_low: number;
  range_high: number;
  error: number;
  in_range: boolean;
};

export type Season = { id: number; name: string; kind: string; start_date: string; end_date: string };

export type History = {
  season: Season;
  marks: Mark[];
  workouts: Workout[];
  mileage: { id: number; week_start: string; miles: number }[];
  season_bests: Record<string, number>;
  timeline: TimelineRow[];
  snapshots: { created_at: string; trigger: string; predictions: Record<string, [number, number, number]>; limiter: string | null }[];
};

export type Meta = {
  events: { code: string; name: string; group: string }[];
  venues: string[];
  relay_legs: string[];
  xc_events: string[];
  workout_types: string[];
  prediction_types: string[];
  predicted_events: string[];
};
