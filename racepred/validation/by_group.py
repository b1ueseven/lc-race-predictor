"""How well the live predictions do for different kinds of athletes, on the high school season pages.

Splits the races behind reports/public_numbers.md by boys and girls, grade, speed, and how much the athlete had
raced the event before. Two things make it a fairer test than one overall number:

* **Left-out teams.** Each team is predicted with the high school correction, the likely ranges and the first-race
  shift refitted on the other nine, so no team is scored by a fit that saw it. The general models under them come from
  college club results and never saw a high school race.
* **Known beforehand.** Every group is decided from what was known before the race. Speed goes by the predicted
  time, never the result: sorting by results would put each athlete's good days in the fast group and their bad
  days in the slow one, and make both look badly predicted.

Speed groups are cut separately for each event and sex, on every athlete's typical predicted time that season, so
"fastest tenth" means the fastest tenth of athletes on these teams, not of races and not of the state.

The 95% ranges resample whole athletes, since one athlete's races aren't independent of each other.

"Best" is repeating the athlete's fastest time in the event from the past year, compared on the same races.

Dates inside a season are estimated from race order (racepred.ingest.athletic_season), so history from *other*
events is only roughly in order. The pages start in 2023 (cross country in fall 2022), so an older athlete's
earlier seasons are missing in 2023; the by-grade table is repeated for 2024 on.

Usage:
    python -m racepred.validation.by_group --hs data/hs_athletic.db --out reports/accuracy_by_group_v1.md
"""

from __future__ import annotations

import argparse
import datetime as dt
import multiprocessing as mp
import os
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from racepred.db import connect
from racepred.models import hs_middle, live
from racepred.validation import hs_seasons, likely_range as range_fit, season_openers
from racepred.validation.hs_seasons import EVENTS, _fat
from server.coach_api.predictions import LOOKBACK_DAYS, MODEL_VERSION, Inputs, predict_all, range_case

SEXES = {"M": "Boys", "F": "Girls"}
SPEEDS = ("Fastest tenth", "Rest of the fastest third", "Middle third", "Slowest third")
SPEED_CUTS = (0.10, 1 / 3, 2 / 3)
HISTORY = ("Never, or over a year ago", "1 race in the past year", "2 races", "3 to 5 races", "6 or more races")
SEASON = ("Already raced it this season", "First race of the season", "New event")
RESAMPLES = 1000
SMALL = 200  # races; a smaller group is marked in the tables


@dataclass
class Race:
    athlete: str
    team: str
    sex: str
    grade: int | None
    event: str
    season: int
    actual: float
    predicted: float
    low: float
    high: float
    best: float | None  # fastest in the event in the year before
    n_year: int         # races in the event in the year before
    this_season: bool   # already raced it this season
    speed: str = ""
    case: str = ""      # which range the app uses (predictions.range_case)
    n_case: int = 0

    @property
    def miss(self) -> float:
        return abs(self.actual - self.predicted) / self.actual

    @property
    def history(self) -> str:
        n = self.n_year
        return HISTORY[n if n < 3 else 3 if n < 6 else 4]

    @property
    def moment(self) -> str:
        return SEASON[0 if self.this_season else 1 if self.n_year else 2]


def grades(conn) -> dict[tuple[str, int], int]:
    """(athlete, track season) -> grade, from the track pages."""
    return {(a, int(y)): int(g) for a, y, g in conn.execute(
        """
        SELECT DISTINCT a.source_athlete_id, substr(r.event_date, 1, 4), r.grade
        FROM result r JOIN athlete a USING (athlete_id)
        WHERE r.source_id = 'athletic.net_manual' AND r.grade IS NOT NULL AND r.event_code NOT LIKE 'xc:%'
        """)}


# ---- predictions -------------------------------------------------------------------

def predict_team(job) -> tuple[list[Race], int]:
    """One team's races as the app would have called them, with `weights` (None: the shipped ones)."""
    hist, info, grade_of, weights = job
    live.use(weights)
    out, unpredicted = [], 0
    for aid, marks in hist.items():
        team, sex = info[aid]
        by_day: dict[dt.date, dict] = {}
        for t in marks:
            if t.venue == "xc" or t.event not in EVENTS or t.hand_timed or t.converted:
                continue
            prior = [m for m in marks if m.date < t.date]
            if prior and t.date not in by_day:
                by_day[t.date] = {p["event"]: p for p in predict_all(prior, [], sex, t.date)["predictions"]}
            p = by_day[t.date].get(t.event) if prior else None
            if p is None:
                unpredicted += 1
                continue
            case, n_case = range_case(t.event, Inputs(prior, [], t.date))
            same = [m for m in prior if m.venue != "xc" and m.event == t.event]
            year = [_fat(m) for m in same if (t.date - m.date).days <= LOOKBACK_DAYS]
            out.append(Race(aid, team, sex, grade_of.get((aid, t.date.year)), t.event, t.date.year, t.mark,
                            p["prediction"], p["range_low"], p["range_high"], min(year, default=None), len(year),
                            any(m.date.year == t.date.year for m in same), case=case, n_case=n_case))
    return out, unpredicted


def weights_without(cases: list[hs_seasons.Case], team: str) -> dict:
    """The app's high school weights fitted without one team."""
    rest = [c for c in cases if c.team != team]
    middle = {}
    for event in EVENTS:
        mine = [c for c in rest if c.event == event]
        fits = {"in_season": hs_seasons.fit([c for c in mine if c.sb is not None and c.app is not None])}
        if event in hs_middle.EVENTS:
            fits["opener"] = hs_seasons.fit([c for c in mine if hs_seasons._is_opener(c)],
                                            hs_seasons._opener_features, hs_seasons.opener_base)
        middle[event] = {k: [float(x) for x in w] for k, w in fits.items() if w is not None}
    hs_seasons.cross_validate(rest)  # the opener fit is made on races its own 800/1600 correction never saw
    return {"hs_middle": middle, "season_opener": season_openers.fit(season_openers.build(rest)),
            "likely_range": {}}  # the general models' ranges for now; run() fits this one on the predictions


def _cases(job) -> list[hs_seasons.Case]:
    return hs_seasons.build_cases(*job)


def _refit(job) -> dict:
    return weights_without(*job)


def run(conn, shipped: bool = False, ranges: bool = True) -> tuple[list[Race], int]:
    """(every race predicted, races with nothing earlier to predict from).

    shipped: with the app's weights instead of leaving each team out. ranges=False: without likely_range.
    """
    hist, info = hs_seasons.load(conn)
    grade_of = grades(conn)
    teams = sorted({t for t, sex in info.values()})
    parts = {t: ({a: m for a, m in hist.items() if info[a][0] == t and info[a][1] in SEXES},
                 {a: i for a, i in info.items() if i[0] == t}) for t in teams}
    with mp.Pool(os.cpu_count()) as pool:
        weights = [None] * len(teams)
        if not shipped:
            cases = [c for got in pool.map(_cases, parts.values(), chunksize=1) for c in got]
            weights = pool.map(_refit, [(cases, t) for t in teams], chunksize=1)
        jobs = [(*parts[t], grade_of, w) for t, w in zip(teams, weights)]
        done = pool.map(predict_team, jobs, chunksize=1)
    races = [r for got, _ in done for r in got]
    if ranges and not shipped:
        races = range_fit.leave_one_team_out(races)
    set_speed(races)
    return races, sum(n for _, n in done)


def set_speed(races: list[Race]) -> None:
    typical = defaultdict(list)
    for r in races:
        typical[r.event, r.sex, r.athlete, r.season].append(r.predicted)
    seasons = defaultdict(list)
    for (event, sex, *_), times in typical.items():
        seasons[event, sex].append(float(np.median(times)))
    cuts = {k: np.quantile(v, SPEED_CUTS) for k, v in seasons.items()}
    for r in races:
        r.speed = SPEEDS[int(np.searchsorted(cuts[r.event, r.sex], r.predicted, side="right"))]


# ---- scoring -----------------------------------------------------------------------

def summary(races: list[Race], seed: int = 0) -> dict:
    miss = np.array([r.miss for r in races])
    hit = np.array([r.low <= r.actual <= r.high for r in races], float)
    lean = np.array([(r.actual - r.predicted) / r.actual for r in races])
    ids = {a: i for i, a in enumerate(sorted({r.athlete for r in races}))}
    who = np.array([ids[r.athlete] for r in races])
    per = np.stack([np.bincount(who, x, len(ids)) for x in (np.ones(len(races)), miss, hit)], 1)
    draws = np.random.default_rng(seed).multinomial(len(ids), np.full(len(ids), 1 / len(ids)), RESAMPLES) @ per
    again = [r for r in races if r.best is not None]
    out = {"races": len(races), "athletes": len(ids), "miss": miss.mean() * 100, "hit": hit.mean() * 100,
           "lean": lean.mean() * 100, "miss_ci": np.percentile(draws[:, 1] / draws[:, 0], (2.5, 97.5)) * 100,
           "hit_ci": np.percentile(draws[:, 2] / draws[:, 0], (2.5, 97.5)) * 100, "gain": None}
    if again:
        app = np.array([r.miss for r in again])
        best = np.array([abs(r.actual - r.best) / r.actual for r in again])
        w = np.array([ids[r.athlete] for r in again])
        per = np.stack([np.bincount(w, x, len(ids)) for x in (np.ones(len(again)), best - app)], 1)
        d = np.random.default_rng(seed).multinomial(len(ids), np.full(len(ids), 1 / len(ids)), RESAMPLES) @ per
        with np.errstate(invalid="ignore"):  # a draw can miss every athlete with a best
            gain_ci = np.nanpercentile(d[:, 1] / d[:, 0], (2.5, 97.5)) * 100
        out |= {"again": len(again), "app_again": app.mean() * 100, "best_again": best.mean() * 100,
                "gain": (best - app).mean() * 100, "gain_ci": gain_ci}
    return out


HEAD = ["| Races | Number | Athletes | Average miss | 95% range | In the likely range | 95% range | Lean | "
        "Repeating the best | Gressen, same races |", "|---|" + "---:|" * 9]


def row(name: str, races: list[Race]) -> str:
    if not races:
        return f"| {name} | 0 |" + " - |" * 8
    s = summary(races)
    versus = "- | -"
    if s["gain"] is not None:
        lo, hi = s["gain_ci"]
        note = " (tie)" if lo <= 0 <= hi else ""
        versus = f"{s['best_again']:.2f}% | {s['app_again']:.2f}%{note}"
    small = " *" if len(races) < SMALL else ""
    return (f"| {name}{small} | {s['races']:,} | {s['athletes']:,} | {s['miss']:.2f}% | "
            f"{s['miss_ci'][0]:.2f} to {s['miss_ci'][1]:.2f} | {s['hit']:.0f}% | {s['hit_ci'][0]:.0f} to "
            f"{s['hit_ci'][1]:.0f} | {s['lean']:+.2f}% | {versus} |")


def split(races, key, order, names=None) -> list[str]:
    return [*HEAD, *(row((names or {}).get(k, str(k)), [r for r in races if key(r) == k]) for k in order)]


def seconds(races: list[Race], groups: list[tuple[str, callable]]) -> list[str]:
    out = ["| Event | " + " | ".join(n for n, _ in groups) + " |", "|---|" + "---:|" * len(groups)]
    for e in EVENTS:
        cells = []
        for _, keep in groups:
            g = [abs(r.actual - r.predicted) for r in races if r.event == e and keep(r)]
            cells.append(f"{np.mean(g):.2f}" + (" *" if len(g) < SMALL else "") if g else "-")
        out.append(f"| {e} | " + " | ".join(cells) + " |")
    return out


def cells(races: list[Race]) -> list[tuple[str, list[Race]]]:
    """Event x sex x speed x season stage: where the weak spots are."""
    by = defaultdict(list)
    for r in races:
        by[r.event, r.sex, r.speed, r.moment].append(r)
    return [(f"{e}, {SEXES[s].lower()}, {sp.lower()}, {m.lower()}", g) for (e, s, sp, m), g in by.items()
            if len(g) >= 60]


def races_needed(races: list[Race], event: str, cut: float, seed: int = 0) -> int:
    """Races after a logged workout before a `cut` share off the average miss could be told from luck.

    Real misses, plus an imagined workout signal that explains just enough of them to give that cut. Then the
    usual count for a paired comparison (95% sure, 80% chance of seeing it).
    """
    e = np.array([(r.actual - r.predicted) / r.actual for r in races if r.event == event and r.this_season])
    cap = np.quantile(np.abs(e), 0.99)
    e = np.clip(e - np.median(e), -cap, cap)
    explained = 1 - (1 - cut) ** 2
    rng = np.random.default_rng(seed)
    needed = []
    for _ in range(50):
        signal = explained * e + np.sqrt(explained * (1 - explained)) * e.std() * rng.standard_normal(len(e))
        closer = np.abs(e) - np.abs(e - signal)
        needed.append(2.8 ** 2 * closer.var() / closer.mean() ** 2)
    return int(round(float(np.median(needed)), -1))


def workouts_section(races: list[Race]) -> list[str]:
    cuts = (0.05, 0.10)
    return [
        "## Race results plus workouts: can't be measured yet", "",
        "These pages hold race results only, so nothing here says whether workouts make predictions closer. How much a "
        "workout moves a prediction is still a guess (racepred/models/sprint_reps.py). To find out, races need a "
        "workout of the kind that counts (flying 30s, or 120 to 300 meter reps) logged in the six weeks before.", "",
        "Rough number of those races needed before the difference could be told from luck, from how much real "
        "in-season races vary:", "",
        "| Event | If workouts cut the average miss by 5% | By 10% |", "|---|---:|---:|",
        *(f"| {e} | {races_needed(races, e, cuts[0]):,} | {races_needed(races, e, cuts[1]):,} |"
          for e in ("100m", "200m", "400m")), "",
        "The coach app keeps score by itself: Track Record compares each prediction with race results alone, on "
        "the races where workouts changed it.", ""]


def report(races: list[Race], unpredicted: int, shipped: list[Race]) -> str:
    total = len(races) + unpredicted
    seasoned = [r for r in races if r.this_season]
    weak = sorted(((n, g) for n, g in cells(races)), key=lambda x: np.mean([r.low <= r.actual <= r.high for r in x[1]]))
    girls = lambda s: (lambda r: r.sex == s)  # noqa: E731
    return "\n".join([
        "# Accuracy for different kinds of athletes",
        "",
        f"Written by `python -m racepred.validation.by_group` with model version {MODEL_VERSION}. "
        "How groups and scores are made is explained at the top of that file. Ten high school teams, 2023-2026, "
        "de-identified. **Every team is scored by a fit that never saw it.**",
        "",
        "Average miss and lean are shares of the race time. Lean is result minus prediction: plus means athletes ran "
        "slower than predicted. The likely range is built to hold 80%. \"Repeating the best\" is the past year's best "
        "on the races that have one. \"(tie)\" means the difference could be chance. "
        f"\\* marks groups under {SMALL} races.",
        "",
        "## Overall",
        "",
        *HEAD, row("All, teams left out", races), row("All, live weights (front page)", shipped),
        "",
        f"{unpredicted:,} of {total:,} races ({unpredicted / total:.0%}) had nothing earlier to predict from and got "
        "no prediction.",
        "",
        "## Boys and girls", "", *split(races, lambda r: r.sex, "MF", SEXES),
        "",
        "## Grade", "", *split(races, lambda r: r.grade, (9, 10, 11, 12)),
        "",
        "2024 on only, when earlier seasons were there to use:", "",
        *split([r for r in races if r.season >= 2024], lambda r: r.grade, (9, 10, 11, 12)),
        "",
        "Only races in an event already run that season, so grades are compared at the same stage:", "",
        *split(seasoned, lambda r: r.grade, (9, 10, 11, 12)),
        "",
        "## Speed", "", *split(races, lambda r: r.speed, SPEEDS),
        "",
        "Only races in an event already run that season:", "", *split(seasoned, lambda r: r.speed, SPEEDS),
        "",
        "## How much the athlete had raced the event", "", *split(races, lambda r: r.history, HISTORY),
        "",
        "## Point in the season", "", *split(races, lambda r: r.moment, SEASON),
        "",
        "## Event", "", *split(races, lambda r: r.event, EVENTS),
        "",
        "## Season", "", *split(races, lambda r: r.season, sorted({r.season for r in races})),
        "",
        "## Average miss in seconds", "",
        *seconds(races, [("All", lambda r: True), *((SEXES[s], girls(s)) for s in "MF")]), "",
        *seconds(races, [(f"Grade {g}", (lambda r, g=g: r.grade == g)) for g in (9, 10, 11, 12)]), "",
        *seconds(races, [(s, (lambda r, s=s: r.speed == s)) for s in SPEEDS]), "",
        *seconds(races, [(s, (lambda r, s=s: r.history == s)) for s in HISTORY]),
        "",
        "## Weakest and strongest corners", "",
        "Event, sex, speed and point in the season together, groups of 60 races or more. The ten where the likely "
        "range held least, then the five where it held most.", "",
        *HEAD, *(row(n, g) for n, g in weak[:10]), *(row(n, g) for n, g in weak[-5:]),
        "",
        *workouts_section(races),
    ])


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--hs", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    conn = connect(args.hs)
    races, unpredicted = run(conn)
    text = report(races, unpredicted, run(conn, shipped=True)[0])
    if args.out:
        args.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
