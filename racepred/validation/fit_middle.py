"""Fit the 800m and 1600m models and test them on athletes they never saw.

Steps, for each target event:
1. Noise floor: how much the same athlete's time varies between
   back-to-back races. No model can be much more accurate than that.
2. 5-fold cross-validation by athlete: fit on 4/5 of athletes, score on
   the other 1/5. Every race is predicted only from marks run before it
   (walk-forward), by a model that never saw that athlete. The
   date-weighting half-life is chosen this way too.
3. Compare with simple benchmarks: repeat the last race, repeat the best
   of the past year, and (without a mark in the event) the standard
   distance conversion from another event.
4. Fit on everything and save the parameters.

Usage:
    python -m racepred.validation.fit_middle --db data/results.db \
        [--team-csv team.csv] --out reports/model_middle_v1.md --save-params

The team CSV has columns athlete,sex,date,event,mark (sex M/F, ISO date,
event code such as 400m, 800m, 1600m, mile, 3200m; mark in seconds) and an
optional venue column (outdoor/indoor). Use anonymous athlete IDs; the file
must stay out of the repo. Team races are scored, never fitted on.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import math
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from racepred.db import connect
from racepred.models.fitted_middle import (
    DISTANCE_EXPONENT, DISTANCES, FAMILY_DISTANCE, FAMILY_OF, LOOKBACK_DAYS, OTHER_INPUTS, PARAMS_DIR, SANE, TARGETS,
    TIERS, FittedMiddle, Marks, to_family,
)
from racepred.validation.splits import athlete_fold

HALF_LIVES = (30, 60, 120, 240, math.inf)
FOLDS = 5
CODES = tuple(DISTANCES)


@dataclass
class Race:
    day: dt.date
    code: str
    family: str
    mark: float  # family equivalent
    venue: str


@dataclass
class Case:
    athlete: str
    sex: str
    target: str
    code: str
    venue: str
    actual: float  # family equivalent
    marks: Marks
    other_raw: dict = field(default_factory=dict)  # best raw (code, mark) per other family
    predictions: dict = field(default_factory=dict)
    fitted_range: tuple | None = None
    day: dt.date | None = None


def _add(hist, athlete, sex, day, code, mark, venue):
    if code not in FAMILY_OF or sex not in ("M", "F"):
        return
    fam, eq = to_family(code, mark)
    lo, hi = SANE[fam]
    if lo <= eq <= hi:
        hist[athlete]["sex"] = sex
        hist[athlete]["races"].append(Race(day, code, fam, eq, venue))


def _new_hist():
    return defaultdict(lambda: {"sex": None, "races": []})


def history_from_db(conn):
    rows = conn.execute(
        f"""
        SELECT r.athlete_id, a.sex, r.event_code, r.event_date, r.mark, m.venue_type
        FROM result r JOIN athlete a ON a.athlete_id = r.athlete_id
        JOIN meet m ON m.meet_id = r.meet_id
        WHERE r.event_code IN ({', '.join('?' for _ in CODES)})
          AND r.status = 'ok' AND r.mark IS NOT NULL AND r.relay_leg IS NULL
          AND m.venue_type IN ('outdoor', 'indoor', 'xc')
        """, CODES).fetchall()
    hist = _new_hist()
    for aid, sex, code, day, mark, venue in rows:
        _add(hist, f"nrcd:{aid}", sex, dt.date.fromisoformat(day), code, mark, venue)
    return _sorted(hist)


def history_from_csv(path: Path):
    hist = _new_hist()
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            _add(hist, r["athlete"], r["sex"], dt.date.fromisoformat(r["date"]), r["event"],
                 float(r["mark"]), r.get("venue") or "outdoor")
    return _sorted(hist)


def _sorted(hist):
    for h in hist.values():
        h["races"].sort(key=lambda r: r.day)
    return dict(hist)


def build_cases(hist, target: str) -> list[Case]:
    cases = []
    for aid, h in hist.items():
        races = h["races"]
        for t in races:
            if t.family != target:
                continue
            prior = [r for r in races if r.day < t.day and (t.day - r.day).days <= LOOKBACK_DAYS]
            same = sorted((r for r in prior if r.family == target), key=lambda r: r.day, reverse=True)
            others, raw = {}, {}
            for fam in OTHER_INPUTS[target]:
                rs = [r for r in prior if r.family == fam]
                if rs:
                    best = min(rs, key=lambda r: r.mark)
                    others[fam] = best.mark
                    raw[fam] = (best.code, to_family(best.code, best.mark)[1])
            if not same and not others:
                continue
            m = Marks(h["sex"], [((t.day - r.day).days, r.mark, r.venue) for r in same], others,
                      t.venue == "indoor", t.code, same[0].code if same else None)
            cases.append(Case(aid, h["sex"], target, t.code, t.venue, t.mark, m, raw, day=t.day))
    return cases


def benchmarks(cases: list[Case]) -> None:
    for c in cases:
        if c.marks.prior:
            c.predictions["last"] = c.marks.prior[0][1]
            c.predictions["best"] = min(x for _, x, _ in c.marks.prior)
        else:
            # Standard conversion from the nearest other event by distance.
            dist = lambda f: FAMILY_DISTANCE[f]  # noqa: E731
            fam = min(c.marks.others, key=lambda f: abs(math.log(dist(f) / dist(c.target))))
            c.predictions["convert"] = c.marks.others[fam] * (dist(c.target) / dist(fam)) ** DISTANCE_EXPONENT


def noise_floor(hist, target: str, max_days: int = 14) -> dict:
    diffs = defaultdict(list)
    for h in hist.values():
        rs = [r for r in h["races"] if r.family == target]
        for a, b in zip(rs, rs[1:]):
            if 0 < (b.day - a.day).days <= max_days and a.venue == b.venue:
                diffs[h["sex"]].append(abs(b.mark - a.mark))
    return {s: {"pairs": len(d), "mean_gap": statistics.fmean(d),
                "floor_mae": statistics.fmean(d) / math.sqrt(2)}
            for s, d in diffs.items() if d}


def cross_validate(cases: list[Case], target: str, half_life: float, name="fitted") -> None:
    folds = defaultdict(list)
    for c in cases:
        folds[athlete_fold(c.athlete, FOLDS)].append(c)
    for k in range(FOLDS):
        train = [(c.marks, c.actual) for j in range(FOLDS) if j != k for c in folds[j]]
        model = FittedMiddle(target, half_life).fit(train)
        for c in folds[k]:
            r = model.predict(c.marks)
            if r:
                c.predictions[name] = r["prediction"]
                c.fitted_range = (r["range_low"], r["range_high"])


def score_with(cases, model: FittedMiddle) -> None:
    for c in cases:
        r = model.predict(c.marks)
        if r:
            c.predictions["fitted"] = r["prediction"]
            c.fitted_range = (r["range_low"], r["range_high"])


def _mae(cases, key):
    e = [abs(c.predictions[key] - c.actual) for c in cases if key in c.predictions]
    return statistics.fmean(e) if e else float("nan")


def _fmt(cases, key):
    e = [c.predictions[key] - c.actual for c in cases if key in c.predictions]
    return f"{statistics.fmean(map(abs, e)):.2f}" if e else ""


def _table(groups):
    lines = ["| Group | Races | Athletes | Model avg error (s) | Bias (s) | Repeat last race (s) | "
             "Repeat best of past year (s) | Standard conversion (s) | Inside 80% range |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, cs in groups.items():
        cs = [c for c in cs if "fitted" in c.predictions]
        if not cs:
            continue
        err = [c.predictions["fitted"] - c.actual for c in cs]
        hit = np.mean([c.fitted_range[0] <= c.actual <= c.fitted_range[1] for c in cs])
        lines.append(f"| {name} | {len(cs)} | {len({c.athlete for c in cs})} | "
                     f"{np.mean(np.abs(err)):.2f} | {np.mean(err):+.2f} | {_fmt(cs, 'last')} | "
                     f"{_fmt(cs, 'best')} | {_fmt(cs, 'convert')} | {hit:.0%} |")
    return lines


def _tier(c):
    fast, mid = TIERS[c.target][c.sex]
    p = c.predictions.get("fitted", c.actual)
    return "fast" if p < fast else "mid" if p < mid else "slow"


def groups(cases):
    has = [c for c in cases if c.marks.prior]
    none = [c for c in cases if not c.marks.prior]
    g = {"All": cases, "Has a mark in the event": has, "No mark in the event": none}
    for sex, label in (("M", "Men"), ("F", "Women")):
        g[f"{label}, has mark"] = [c for c in has if c.sex == sex]
        for tier in ("fast", "mid", "slow"):
            g[f"{label}, has mark, {tier} tier"] = [c for c in has if c.sex == sex and _tier(c) == tier]
        g[f"{label}, no mark"] = [c for c in none if c.sex == sex]
    g["Indoor races, has mark"] = [c for c in has if c.venue == "indoor"]
    g["Outdoor races, has mark"] = [c for c in has if c.venue == "outdoor"]
    for fam in OTHER_INPUTS[cases[0].target] if cases else ():
        g[f"No mark in the event, has {fam}"] = [c for c in none if fam in c.marks.others]
    return g


def exponent_check(hist, pairs=(("1500m", "mile"), ("1500m", "1600m"), ("3000m", "3200m"),
                                ("3000m", "5000m"), ("800m", "1600m"), ("1500m", "800m")),
                   max_days=45):
    """Median distance exponent between two events run within max_days by the same athlete."""
    out = []
    for x, y in pairs:
        ex = []
        for h in hist.values():
            xs = [r for r in h["races"] if r.code == x]
            ys = [r for r in h["races"] if r.code == y]
            for a in xs:
                for b in ys:
                    if abs((a.day - b.day).days) <= max_days:
                        ta = a.mark * (DISTANCES[x] / _fam_dist(a)) ** DISTANCE_EXPONENT
                        tb = b.mark * (DISTANCES[y] / _fam_dist(b)) ** DISTANCE_EXPONENT
                        ex.append(math.log(tb / ta) / math.log(DISTANCES[y] / DISTANCES[x]))
        if ex:
            out.append((x, y, len(ex), float(np.median(ex))))
    return out


def _fam_dist(r):
    return {"400": 400.0, "800": 800.0, "1600": 1600.0, "3200": 3200.0, "xc": 3200.0}[r.family]


def run(conn, team_csv=None, save=False):
    hist = history_from_db(conn)
    team_hist = history_from_csv(team_csv) if team_csv else {}
    lines = ["# 800m and 1600m models v1", "",
             "Every race is predicted only from marks run in the 365 days before it, by a model "
             "fitted on other athletes (5-fold cross-validation by athlete). Data: NRCD college club "
             "results, indoor and outdoor track. 1500m and mile races count as 1600s and 3000m, "
             "3200m, 2 mile and 5000m as 3200s, converted with time x (distance ratio)^"
             f"{DISTANCE_EXPONENT}. Errors are in 800m or 1600m-equivalent seconds.", ""]
    for target in TARGETS:
        cases = build_cases(hist, target)
        benchmarks(cases)
        nf = noise_floor(hist, target)
        cv = {}
        for hl in HALF_LIVES:
            for c in cases:
                c.predictions.pop("fitted", None)
            cross_validate(cases, target, hl)
            cv[hl] = _mae(cases, "fitted")
        best_hl = min(cv, key=cv.get)
        for c in cases:
            c.predictions.pop("fitted", None)
        cross_validate(cases, target, best_hl)
        lines += [f"## {target}m", "",
                  f"{len(cases)} races by {len({c.athlete for c in cases})} athletes with at least one "
                  "earlier mark.", "",
                  "### Noise floor (back-to-back races within 14 days, same venue type)", "",
                  "| Sex | Pairs | Avg change (s) | Best possible avg error (s) |",
                  "|---|---:|---:|---:|"]
        for s, v in sorted(nf.items()):
            lines.append(f"| {s} | {v['pairs']} | {v['mean_gap']:.2f} | {v['floor_mae']:.2f} |")
        lines += ["", "### Date-weighting half-life (cross-validated avg error, s)", "",
                  "| Half-life (days) | Avg error (s) |", "|---|---:|"]
        for hl, e in cv.items():
            lines.append(f"| {'none' if math.isinf(hl) else hl} | {e:.3f} |")
        lines += ["", f"Chosen: {'none' if math.isinf(best_hl) else best_hl}.", "",
                  "### Held-out athletes", "", *_table(groups(cases)), ""]
        model = FittedMiddle(target, best_hl).fit([(c.marks, c.actual) for c in cases])
        if team_hist:
            tcases = build_cases(team_hist, target)
            benchmarks(tcases)
            score_with(tcases, model)
            lines += ["### Team races (not fitted on)", "", *_table(groups(tcases)), ""]
        if save:
            model.save(PARAMS_DIR / f"fitted_{target}_v1.json")
    lines += ["## Distance conversion check", "",
              "Median exponent between two events run within 45 days by the same athlete "
              f"(model uses {DISTANCE_EXPONENT}). Athletes who race both are not a random sample, "
              "and form changes between the races, so these are rough.", "",
              "| From | To | Pairs | Median exponent |", "|---|---|---:|---:|"]
    for x, y, n, e in exponent_check(hist):
        lines.append(f"| {x} | {y} | {n} | {e:.3f} |")
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description="Fit and test the 800m and 1600m models.")
    p.add_argument("--db", type=Path, default=Path("data/results.db"))
    p.add_argument("--team-csv", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--save-params", action="store_true")
    a = p.parse_args(argv)
    text = run(connect(a.db), a.team_csv, a.save_params)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
