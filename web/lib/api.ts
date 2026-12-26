// Small client for the coach API (served under /api by next.config.ts).

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** The request never got an answer: no connection, or it dropped. */
export class ConnectionError extends Error {}

/* What a coach reads when an answer comes without words of its own, such as Vercel turning a request away before
   it reaches the server. The server's own errors carry a "detail" and are shown as they are. */
const BUSY = "Gressen is busy right now. Wait a minute, then try again.";
const BLOCKED = "Your browser needs a quick check. Reload the page to continue.";
const BROKEN = "Something went wrong on our side. Try again in a minute.";
const OFFLINE = "No connection. Check your internet, then try again.";
const OTHER = "That didn't work. Try again in a minute.";

/** Whether trying the same thing again could work, as opposed to an answer like "Athlete not found". */
export const canRetry = (message: string) => [BUSY, BLOCKED, BROKEN, OFFLINE, OTHER].includes(message);

function plainMessage(res: Response): string {
  if (res.headers.get("x-vercel-mitigated") === "challenge") return BLOCKED;
  if (res.status === 429) return BUSY;
  return res.status >= 500 ? BROKEN : OTHER;
}

/** Waits before asking again, in ms. Only for loading, which is safe to repeat; a save is never sent twice. */
const WAITS = [1000, 3000];
const LONGEST_WAIT = 10_000;

/** How long to wait before asking again, or null to stop and show the error. */
function nextWait(res: Response | null, tried: number): number | null {
  if (tried >= WAITS.length) return null;
  if (res) {
    if (![429, 502, 503, 504].includes(res.status)) return null;
    // Only opening a page can pass Vercel's browser check, so asking again from here can't help.
    if (res.headers.get("x-vercel-mitigated")) return null;
  }
  const asked = Number(res?.headers.get("retry-after") ?? 0) * 1000 || 0;
  if (asked > LONGEST_WAIT) return null;
  // A little random, so several coaches turned away together don't all come back together.
  return Math.max(asked, WAITS[tried]) * (1 + Math.random() / 2);
}

export const DEMO_BLOCKED = "demo-blocked";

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
  const loading = !rest.method || rest.method === "GET";
  for (let tried = 0; ; tried++) {
    let res: Response, text: string;
    try {
      res = await fetch(`/api${path}`, {
        credentials: "same-origin",
        ...rest,
        headers: json !== undefined ? { "Content-Type": "application/json", ...(rest.headers ?? {}) } : rest.headers,
        body: json !== undefined ? JSON.stringify(json) : rest.body,
      });
      text = await res.text();
    } catch {
      const wait = loading ? nextWait(null, tried) : null;
      if (wait === null) throw new ConnectionError(OFFLINE);
      await new Promise((r) => setTimeout(r, wait));
      continue;
    }
    let body: unknown = null, readable = true;
    try { body = text ? JSON.parse(text) : null; } catch { readable = false; } // a web page instead of an answer
    if (res.ok && readable) return body as T;
    const said = detail(body, "");
    const wait = loading && !said ? nextWait(res, tried) : null;
    if (wait !== null) { await new Promise((r) => setTimeout(r, wait)); continue; }

    // A change tried on the demo team: Shell says why nothing happened, whatever the page does with the error.
    if (res.headers.get("x-demo-blocked") && path !== "/auth/theme") window.dispatchEvent(new Event(DEMO_BLOCKED));
    if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/")) {
      window.location.href = "/login";
    }
    throw new ApiError(res.status, said || plainMessage(res));
  }
}

// ---- types ------------------------------------------------------------------

export type Me = { coach_id: number; name: string; email: string; team_id: number; team_name: string; role: string; share_for_models: boolean;
  theme?: { accent: string | null; mode: "system" | "light" | "dark" } | null; team_logo?: number | null;
  /** A head coach set this password: choose a new one before using the app. */
  temporary_password?: boolean;
  /** The Terms of Use in use (none while they're off), and whether this coach still has to agree to them. */
  terms_version?: string | null;
  must_agree?: boolean;
  /** Runs Gressen: gets the Founding Teams page. */
  owner?: boolean;
  /** A founding team, and the day its free time ends (none for the owner's own team). */
  founding?: boolean;
  founding_until?: string | null;
  /** Looking at the demo team: the day it is set on. */
  demo_today?: string | null };

export type Summary = {
  predictions: Record<string, [number, number, number]>;
  own: string[];
  /** Events with fewer than two races behind the prediction. */
  less_certain: string[];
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
  /** The coach's pick, else the group their races put them in (server/coach_api/groups.py). */
  event_group: string | null;
  event_group_2: string | null;
  event_group_picked: boolean;
  /** What their races say, whether or not a coach picked. */
  event_group_auto: string | null;
  active: boolean;
  notes: string | null;
};

/** Which workouts can move a sprint prediction (WORKOUT_RULES in server/coach_api/predictions.py). */
export type WorkoutRules = { rep_types: string[]; distances: number[]; no_trust_effort: number; days: number };

export type Basis = { races: number; own_event: boolean; days: number; estimated: boolean };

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
  /** The races behind it in the past year: in the event, or (own_event false) in the events it's estimated from. */
  basis?: Basis | null;
  /** How much workouts moved it, in seconds (negative = faster), and the one behind most of that. */
  workouts?: { shift: number; date: string; distance_m: number; count: number } | null;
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
  notes?: string[];
  /** Track events raced in the past year that Gressen has no predictions for yet. */
  unpredicted?: string[];
  /** Workouts moved a prediction, by amounts that are still guesses. */
  workouts_estimated?: boolean;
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
  /** The date is an estimate from race order, not from a meet. */
  date_estimated?: boolean;
  /** Set on races that were a PR when they were run (race lists and just-saved races). */
  pr?: PrInfo | null;
};

/** A race that beat every earlier race in the event. current: it still stands. */
export type PrInfo = { event: string; previous: number; improvement: number; current: boolean };
export type StandingPr = PrInfo & { id: number; mark: number; hand_timed: boolean; wind: number | null; date: string; estimated?: boolean; meet: string | null };

export type Workout = {
  id: number;
  date: string;
  workout_type: string;
  description: string | null;
  distance_m: number | null;
  rep_times: number[];
  rest_min: number | null;
  fatigue: number | null;
  effort: number | null;
  timing: string | null;
  notes: string | null;
};

export type TimelineRow = {
  date: string;
  estimated?: boolean;
  event: string;
  actual: number;
  wind: number | null;
  // App model (null when the model had no prediction for that race)
  predicted: number | null;
  range_low: number | null;
  range_high: number | null;
  error: number | null;
  in_range: boolean | null;
  formulas: { formula_id: number; name: string; predicted: number; error: number }[];
  pick: { pick_id: number; predicted: number; error: number; created_at: string | null } | null;
};

export type AccuracyRow = { event: string; source: string; label: string; races: number; avg_miss: number; bias: number; closest: number };

export type Formula = {
  id: number;
  name: string;
  target_event: string;
  source_event: string;
  source_mark: "season_best" | "pr" | "recent";
  multiplier: number;
  offset: number;
  sex: "M" | "F" | null;
  active: boolean;
  notes: string | null;
  formula: string;
};

export type FormulaResult = {
  formula_id: number;
  name: string;
  target_event: string;
  formula: string;
  predicted: number | null;
  source: { event: string; mark: number; date: string; which: string } | null;
  missing: string | null;
};

export type Pick = {
  id: number;
  event: string;
  race_date: string;
  mark: number;
  meet: string | null;
  notes: string | null;
  entered_by: string | null;
  created_at: string | null;
  updated_at: string | null;
  locked: boolean;
  result: number | null;
  result_wind: number | null;
  error: number | null;
};

export type CoachView = { today: string; season: string; formulas: FormulaResult[]; picks: Pick[] };

export type Season = { id: number; name: string; label: string; kind: string; start_date: string; end_date: string; races?: number };

export type SeasonAddable = { kind: string; year: number; name: string; label: string; start_date: string; end_date: string };

export type TeamSeasons = {
  seasons: Season[];
  current_season_id: number;
  automatic: boolean;
  automatic_season_id: number;
  can_add: SeasonAddable[];
};

export type ImportRow = {
  line: number; text: string; date: string; estimated: boolean; event: string; relay: boolean; mark: number;
  hand_timed: boolean; venue: string; meet: string | null; season: string; status: "new" | "already" | "adds_date";
};
export type ImportPreview = { races: ImportRow[]; new: number; adds_date: number; already: number; warnings: string[] };

export type History = {
  season: Season;
  marks: Mark[];
  workouts: Workout[];
  mileage: { id: number; week_start: string; miles: number }[];
  season_bests: Record<string, number>;
  timeline: TimelineRow[];
  accuracy: AccuracyRow[];
  snapshots: { created_at: string; trigger: string; predictions: Record<string, [number, number, number]>; limiter: string | null }[];
};

export type Meta = {
  events: { code: string; name: string; group: string }[];
  venues: string[];
  relay_legs: string[];
  xc_events: string[];
  workout_types: string[];
  workout_rules: WorkoutRules;
  prediction_types: string[];
  predicted_events: string[];
};

// ---- team home page -----------------------------------------------------------

export type TeamProfile = {
  name: string; tagline: string | null; location: string | null;
  has_banner: boolean; has_logo: boolean; banner_position: number; banner_x?: number; banner_zoom?: number; version: number;
};

type Who = { athlete_id: number; name: string; sex: "M" | "F" };
/** Event groups on the home lists, so they can be narrowed to one group. */
type Grouped = { groups: string[] };

/** Which way the last few races are going (server/coach_api/trends.py). Every trend label and color comes from it. */
export type TrendName = "improving" | "flat" | "declining";

export type GroupSummary = {
  name: string; athletes: number; improving: number; flat: number; declining: number; recent_prs: number;
  /** Athletes with enough events to compare, and where most of them are furthest behind. */
  compared: number; gap: { labels: string[]; athletes: number } | null;
};

export type TrendRow = Who & Grouped & {
  event: string; event_name: string; season_best: number; season_best_date: string; baseline: number;
  baseline_label: string; races: number; last_race: string;
  /** Where the season best stands against the baseline (negative: ahead). */
  pct: number;
  /** The best of the last few races against earlier this season (negative: faster). It decides the list. */
  trend_pct: number;
  /** Flat because the latest race is the fastest of the last few, though they're slower than earlier. */
  coming_back: boolean;
  /** From only two races. */
  early: boolean;
  /** Every race in the event this season, oldest first. */
  times: number[];
};

export type PrRow = Who & Grouped & {
  event: string; event_name: string; predicted: number; range_low: number; range_high: number;
  pr: number; pr_date: string; gap: number; pct: number;
  /** How clear of the model's usual miss the predicted edge is. */
  chance: "likely" | "possible";
};

export type NewPr = Who & Grouped & { event: string; event_name: string; mark: number; wind: number | null; date: string; meet: string | null; improvement: number; pct: number; estimated: boolean };

/** Too few races for a solid prediction: under two track races in any one event in the past year. */
export type NeedsRaces = Who & Grouped & {
  /** Track races in the past year, and their events, newest first. */
  races: number; events: string[]; last_race: string | null; estimated: boolean;
  xc_races: number; raced_before: boolean;
};

/** What changed in the last week of racing. Null on Home when the team isn't racing. */
export type Week = {
  start: string; end: string;
  /** False: no races this week, so it's the team's last week of racing. */
  current: boolean;
  new_prs: NewPr[]; declining: TrendRow[];
  idle: (Who & { event: string; event_name: string; last_race: string; meet: string | null; days: number })[];
  /** Athletes left out because their latest race has an estimated date. */
  unknown_dates: number;
};

export type Standard = { id: number; name: string; event: string; sex: "M" | "F" | null; mark: number };

export type StandardView = Standard & {
  event_name: string;
  met: (Who & { season_best: number })[];
  close: (Who & { season_best: number | null; predicted: number | null; gap: number; pct: number })[];
};

export type TeamHome = {
  team: TeamProfile;
  season: { id: number; label: string };
  season_note: string | null;
  this_week: Week | null;
  last_race: string | null;
  next_meet: { id: number; name: string; date: string; days: number; venue: "outdoor" | "indoor"; championship: boolean; entries: number; relays: number } | null;
  stats: { athletes: number; races: number; racing: number; improving: number; flat: number; declining: number; recent_prs: number };
  improving: TrendRow[];
  flat: TrendRow[];
  declining: TrendRow[];
  closest_pr: PrRow[];
  recent_prs: NewPr[];
  need_races: NeedsRaces[];
  groups: GroupSummary[];
  /** Active athletes in none of the groups (no races and no pick yet, or something like Throws). */
  ungrouped: number;
  /** Athletes in a group but left out of its counts, with fewer than two races in their last year of racing. */
  few_races: number;
  standards: StandardView[];
  definitions: { trend_pct: number; trend_races: number; recent_races: number; idle_days: number; standard_window_pct: number; recent_pr_days: number };
};

/** GET /athletes/{id}/progress: races per event across seasons, season bests and the app's range over time. */
export type RangePoint = { date: string; predicted: number; low: number; high: number };
export type ProgressPoint = {
  id: number; date: string; time: number; mark: number; hand_timed: boolean; wind: number | null; indoor: boolean;
  meet: string | null; season_id: number; estimated?: boolean;
  /** The app's prediction going into this race (events the app predicts, with races logged before). */
  predicted?: number; pred_low?: number; pred_high?: number; diff?: number; in_range?: boolean;
};
/** How races compared with the app's prediction going in. diff = actual - predicted (negative: faster). */
export type VsApp = { races: number; faster: number; in_range: number; avg_miss: number; avg_diff: number };
export type ProgressSeason = {
  season_id: number; label: string; kind: "xc" | "indoor" | "outdoor"; best: number; best_date: string; best_id: number; change: number | null;
  /** Which way the season's last few races went; null when there are too few to call it. */
  trend: TrendName | null; trend_pct: number | null; coming_back: boolean; early: boolean;
  /** The season best against the best before the season, or the first race (negative: ahead). */
  standing_pct: number | null; standing_from: string | null;
  vs_app: VsApp | null;
};
export type ProgressEvent = {
  event: string; races: number; points: ProgressPoint[]; seasons: ProgressSeason[];
  band: RangePoint[]; now: RangePoint | null; vs_app: VsApp | null;
};
export type Progress = { today: string; events: ProgressEvent[] };

export type MeetSummary = {
  id: number; name: string; date: string; venue: "outdoor" | "indoor"; championship: boolean; notes: string | null;
  entries: number; relays: number;
};

export type Candidate = {
  athlete_id: number; name: string; sex: "M" | "F"; grad_year: number | null; event_group: string | null;
  predicted: number | null; range_low: number | null; range_high: number | null; prediction_type: string | null;
  has_own_mark: boolean | null; season_best: number | null; year_best: number | null; entered?: boolean;
};

/** One event on an imported calendar and what importing it would do (server/coach_api/calendar_import.py). */
export type CalendarRow = {
  key: string;
  name: string; date: string; end_date: string | null; location: string | null; uid: string | null;
  venue: "outdoor" | "indoor"; championship: boolean; note: string | null; suggested: "add" | "link" | "skip";
  /** The meet it matches in the app; sure is false when the coach should confirm the match. */
  meet: { id: number; name: string; date: string } | null; sure: boolean; changes: { date?: string; name?: string };
};
export type CalendarPreview = { url: string | null; older: number; rows: CalendarRow[] };
/** A change on the saved calendar that no coach has reviewed yet. from: the meet's old date or name in the app. */
export type CalendarNews = { key: string; kind: "new" | "moved" | "renamed" | "cancelled"; name: string; date: string; from: string | null };
export type SavedCalendar = { url: string | null; imported_at: string | null };
export type CalendarStatus = SavedCalendar & { checked_at: string | null; error: string | null; news: CalendarNews[] };
export type MeetEntryRow = Candidate & {
  id: number; event: string; events_at_meet: number;
  pick: { id: number; mark: number; locked: boolean } | null;
  result: number | null; result_wind: number | null; error: number | null; in_range: boolean | null;
  /** The result beat every earlier race in the event. */
  pr: boolean;
  /** Seconds it took off the earlier best. */
  pr_gain: number | null;
};

export type RelayLeg = Candidate & { leg_estimate: number | null; last_split: { mark: number; date: string } | null; events_at_meet: number };

export type RelayTeam = {
  id: number; relay: string; leg_event: string; sex: "M" | "F"; squad: string; running_start: number;
  legs: (RelayLeg | null)[]; estimate: number | null;
};

export type MeetPlan = MeetSummary & {
  as_of: string; today: string; upcoming: boolean; entries: MeetEntryRow[]; relay_teams: RelayTeam[];
  relay_defaults: Record<string, number>;
  /** Most events one athlete may run at a meet (individual and relays); null: no limit. */
  event_limit: number | null;
  over_limit: { athlete_id: number; name: string; events: string[] }[];
};

// ---- shareable athlete reports ---------------------------------------------------

export type ReportOptions = { name: "full" | "initial"; meets: boolean; projections: boolean; opportunity: boolean };

export type Report = {
  athlete: { name: string; sex: string; grad_year: number | null; event_group: string | null };
  team: string;
  as_of: string;
  options: ReportOptions;
  races: number;
  first_race: string | null;
  personal_records: { event: string; label: string; mark: number; hand_timed: boolean; wind: number | null; indoor: boolean; date: string; estimated?: boolean; meet: string | null }[];
  season_bests: { season: string; kind: string; races: number; bests: { event: string; label: string; mark: number; hand_timed: boolean; wind: number | null }[] }[];
  projections: { event: string; label: string; prediction: number; range_low: number; range_high: number; tapered: number | null }[] | null;
  /** Names of events raced in the past year that have no predictions; only with projections. */
  unpredicted: string[];
  opportunity: { limiter: string; event: string | null; behind: string | null } | null;
  note: string | null;
  expires_at?: string | null;
};

export type ShareLink = {
  id: number;
  athlete_id: number;
  athlete_name: string;
  token: string;
  path: string;
  label: string | null;
  options: ReportOptions;
  note: string | null;
  created_by: string | null;
  created_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
  views: number;
  last_viewed_at: string | null;
  status: "on" | "off" | "expired" | "inactive";
};

export const SHARE_STATUS: Record<ShareLink["status"], string> = { on: "On", off: "Turned Off", expired: "Expired", inactive: "Athlete Inactive" };

export function shareUrl(l: ShareLink) {
  return typeof window === "undefined" ? l.path : `${window.location.origin}${l.path}`;
}

/** GET /track-record: the app's predictions against the team's real results. */
export type TrackSummary = { races: number; avg_miss: number | null; avg_miss_pct: number | null; lean: number | null; in_range_pct: number | null };
export type TrackCompare = { event: string; source: string; label: string; races: number; app_miss: number; other_miss: number; app_closer: number; other_closer: number };
export type TrackRace = {
  id: number; athlete_id: number; name: string; sex: string; event: string; date: string; meet: string | null; estimated: boolean;
  wind: number | null; actual: number; predicted: number; range_low: number; range_high: number; error: number; in_range: boolean; miss_pct: number;
};
export type TrackRecord = {
  range_pct: number;
  seasons: { id: number; label: string }[];
  overall: TrackSummary & { athletes: number; faster_pct: number | null };
  events: (TrackSummary & { event: string })[];
  moments: (TrackSummary & { moment: "later" | "opener" | "new" })[];
  /** The same races split by athlete: grade "9"-"12", sex "M"/"F", speed "fast"/"middle"/"slow". */
  groups: Record<"grade" | "sex" | "speed", (TrackSummary & { group: string })[]>;
  compare: TrackCompare[];
  saved_ahead: TrackSummary;
  estimated_dates: number;
  not_predicted: number;
  races: { latest: TrackRace[]; biggest: TrackRace[]; saved: TrackRace[] };
};

/** Races whose dates are estimates, one season at a time (server/coach_api/fix_dates.py). */
export type EstimatedRace = {
  id: number; athlete_id: number; name: string; sex: "M" | "F"; event: string; kind: string; venue: string; mark: number;
  hand_timed: boolean; date: string;
};
export type EstimatedDates = {
  total: number; seasons: { id: number; label: string; races: number }[]; season_id: number | null;
  meets: { date: string; name: string }[]; races: EstimatedRace[];
};

/** One meet's results, read from a paste (server/coach_api/meet_results.py). */
export type MeetResultRow = {
  line: number; athlete_id: number; name: string; sex: "M" | "F"; event: string; relay: boolean; mark: number;
  hand_timed: boolean; round: string | null; status: "new" | "adds_date" | "already"; was: string | null;
};
export type MeetResultsPreview = {
  season: string; races: MeetResultRow[]; warnings: string[]; new: number; adds_date: number; already: number;
};
