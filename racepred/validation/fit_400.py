"""Fit the 400m model and compare it with the baseline on held-out athletes.

Steps:
1. Noise floor: how much the same athlete's 400 varies race to race.
   No model can be much more accurate than that.
2. 5-fold cross-validation by athlete: the model is fitted on 4/5 of the
   athletes and scored on the other 1/5, five times, so every race is
   scored by a model that never saw that athlete. The date-weighting
   half-life is chosen this way too.
3. Fit on everything and save the parameters.

Usage:
    python -m racepred.validation.fit_400 --db data/results.db \
        --out reports/fitted_400_v1.md --params racepred/models/params/fitted_400_v1.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import math
import statistics
from collections import defaultdict
from pathlib import Path

from racepred.db import connect
from racepred.models.fitted_400 import Fitted400, Marks
from racepred.validation.backtest import BANDS, band, build_cases, load_history, score
from racepred.validation.splits import athlete_fold

HALF_LIVES = (14, 30, 60, 120, 240, math.inf)
FOLDS = 5


def noise_floor(history, max_days: int = 14) -> dict[str, dict]:
    """Change between an athlete's back-to-back 400s, same venue type, within max_days."""
    diffs = defaultdict(list)
    for races in history.values():
        fours = [r for r in races if r["event_code"] == "400m"]
        for a, b in zip(fours, fours[1:]):
            days = (dt.date.fromisoformat(b["event_date"]) - dt.date.fromisoformat(a["event_date"])).days
            if 0 < days <= max_days and a["venue_type"] == b["venue_type"]:
                diffs[a["sex"]].append(abs(b["mark"] - a["mark"]))
                diffs["All"].append(abs(b["mark"] - a["mark"]))
    out = {}
    for sex, d in diffs.items():
        # If each race = true form + independent noise, the gap between two
        # races has sqrt(2) times the noise of one race. A perfect model of
        # form would still be off by about mean|gap| / sqrt(2).
        out[sex] = {"pairs": len(d), "mean_gap": statistics.fmean(d),
                    "median_gap": statistics.median(d),
                    "floor_mae": statistics.fmean(d) / math.sqrt(2)}
    return out


def cross_validate(cases, half_life: float) -> None:
    """Store out-of-fold predictions in case.predictions['fitted'] and the range."""
    folds = defaultdict(list)
    for c in cases:
        folds[athlete_fold(c.athlete_key, FOLDS)].append(c)
    for k in range(FOLDS):
        train = [(Marks.from_case(c), c.actual) for j in range(FOLDS) if j != k for c in folds[j]]
        model = Fitted400(half_life).fit(train)
        for c in folds[k]:
            r = model.predict(Marks.from_case(c))
            if r:
                c.predictions["fitted"] = r["prediction"]
                c.fitted_range = (r["range_low"], r["range_high"])
            else:  # too rare a combination to fit: use the baseline with a measured range
                base = c.predictions["baseline"]
                lo, hi = model.intervals.get(f"*|{'has_400' if c.prior_400s else 'no_400'}", (-1.5, 1.5))
                c.predictions["fitted"] = base
                c.fitted_range = (base + lo, base + hi)


def _mae(cases, model):
    errs = [abs(c.predictions[model] - c.actual) for c in cases if model in c.predictions]
    return statistics.fmean(errs) if errs else float("nan")


def _row(name, group):
    both = [c for c in group if "fitted" in c.predictions]
    if not both:
        return None
    base = _mae(both, "baseline")
    fit = _mae(both, "fitted")
    within = lambda m: sum(abs(c.predictions[m] - c.actual) <= 0.3 for c in both) / len(both)
    cover_b = sum(c.range_low <= c.actual <= c.range_high for c in both) / len(both)
    cover_f = sum(c.fitted_range[0] <= c.actual <= c.fitted_range[1] for c in both) / len(both)
    width_f = statistics.fmean(c.fitted_range[1] - c.fitted_range[0] for c in both)
    return (f"| {name} | {len(both)} | {base:.2f} | {fit:.2f} | {(fit - base) / base:+.0%} | "
            f"{within('baseline'):.0%} | {within('fitted'):.0%} | {cover_b:.0%} | {cover_f:.0%} | "
            f"±{width_f / 2:.2f} |")


def comparison_table(groups) -> list[str]:
    lines = [
        "| Group | Races | Baseline avg error (s) | Fitted avg error (s) | Change | "
        "Baseline within 0.3 s | Fitted within 0.3 s | Baseline range hit | Fitted range hit | Fitted range (avg half-width) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, group in groups.items():
        row = _row(name, group)
        if row:
            lines.append(row)
    return lines


def report(cases, floor, cv_scores, best, final: Fitted400) -> str:
    with_400 = [c for c in cases if c.prior_400s]
    no_400 = [c for c in cases if not c.prior_400s]
    lines = [
        "# 400m fitted model v1",
        "",
        "Every number below is out-of-sample: each race is predicted by a model fitted without "
        "that athlete (5-fold cross-validation by athlete). Same races, same inputs available "
        "to both models, except the fitted model also uses an 800 PR where there is one.",
        "",
        "## Noise floor",
        "",
        "How much the same athlete's 400 changes between back-to-back races (same venue type, "
        "within 14 days). A model that knew each athlete's true form exactly would still be off "
        "by roughly the last column.",
        "",
        "| Group | Pairs | Avg change (s) | Median change (s) | Implied best possible avg error (s) |",
        "|---|---:|---:|---:|---:|",
    ]
    for sex in ("All", "M", "F"):
        if sex in floor:
            f = floor[sex]
            lines.append(f"| {sex} | {f['pairs']} | {f['mean_gap']:.2f} | {f['median_gap']:.2f} | {f['floor_mae']:.2f} |")
    lines += [
        "",
        "## Fitted vs baseline",
        "",
        "Range hit = share of races whose actual time fell inside the stated range. "
        "The baseline's range is always ±0.35 s; the fitted range targets 80%.",
        "",
        *comparison_table({
            "All": cases,
            "Has prior 400": with_400,
            "No prior 400": no_400,
            "Men, has 400": [c for c in with_400 if c.sex == "M"],
            "Women, has 400": [c for c in with_400 if c.sex == "F"],
            "Men, no 400": [c for c in no_400 if c.sex == "M"],
            "Women, no 400": [c for c in no_400 if c.sex == "F"],
            "Indoor target": [c for c in with_400 if c.venue == "indoor"],
            "Outdoor target": [c for c in with_400 if c.venue == "outdoor"],
        }),
        "",
        "## By level (prior 400 PR)",
        "",
    ]
    bands = defaultdict(list)
    for c in with_400:
        b = band(c)
        if b:
            bands[b].append(c)
    order = [label for sex in ("M", "F") for _, label in BANDS[sex]]
    lines += comparison_table({b: bands[b] for b in order if b in bands})
    lines += [
        "",
        "## Date weighting",
        "",
        "Cross-validated average error for each half-life used to weight past 400s "
        "(a 400 run one half-life ago counts half as much as one run today).",
        "",
        "| Half-life (days) | Avg error (s) |",
        "|---|---:|",
    ]
    for hl, score_ in cv_scores.items():
        label = "none (plain average)" if math.isinf(hl) else f"{hl:g}"
        mark = " ← chosen" if hl == best else ""
        lines.append(f"| {label} | {score_:.3f}{mark} |")
    lines += [
        "",
        "## What the fitted model learned",
        "",
        "Speed-only conversions (no 400 history), fitted on all data: "
        "400 ≈ intercept + slope × mark.",
        "",
        "| Model | Races used | Intercept | Slope | Indoor adj. (s) |",
        "|---|---:|---:|---:|---:|",
    ]
    for key in sorted(final.coefs):
        sex, pat = key.split("|")
        if sex != "*" and pat in ("pr_200", "pr_100", "pr_800"):
            c = final.coefs[key]
            lines.append(f"| {sex}, {pat.replace('pr_', '')} only | {final.counts[key]} | "
                         f"{c[0]:+.2f} | {c[2]:.3f} | {c[1]:+.2f} |")
    lines += [
        "",
        "80% ranges (10th to 90th percentile of past errors), fitted on all data:",
        "",
        "| Group | Low (s) | High (s) |",
        "|---|---:|---:|",
    ]
    for key in sorted(final.intervals):
        lo, hi = final.intervals[key]
        lines.append(f"| {key.replace('|', ', ')} | {lo:+.2f} | {hi:+.2f} |")
    lines += [
        "",
        "## Caveats",
        "",
        "* Collegiate club athletes (NRCD), not high school. Fit again on team data before "
        "trusting the exact constants for a high school roster.",
        "* NRCD's commercial-use status is unconfirmed, so these parameters are for research "
        "until it is.",
        "* Relay splits, workouts, wind and FAT/hand timing aren't in this data, so the model "
        "doesn't use them yet.",
        "",
    ]
    return "\n".join(lines)


def run(db_path: Path, lookback_days: int = 365):
    conn = connect(db_path)
    history = load_history(conn)
    conn.close()
    cases = build_cases(history, lookback_days)
    score(cases)

    cv_scores = {}
    for hl in HALF_LIVES:
        cross_validate(cases, hl)
        cv_scores[hl] = _mae(cases, "fitted")
    best = min(cv_scores, key=cv_scores.get)
    cross_validate(cases, best)

    final = Fitted400(best).fit([(Marks.from_case(c), c.actual) for c in cases])
    return cases, report(cases, noise_floor(history), cv_scores, best, final), final


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Fit and validate the 400m model.")
    parser.add_argument("--db", type=Path, default=Path("data/results.db"))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--params", type=Path, help="Save fitted parameters (JSON) here")
    args = parser.parse_args(argv)
    _, text, final = run(args.db)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    if args.params:
        args.params.parent.mkdir(parents=True, exist_ok=True)
        final.save(args.params)
    print(text)


if __name__ == "__main__":
    main()
