"""Backtest the baseline 400m model on real race history.

For every individual 400m race in the database, the model is given only
the marks the athlete had run before that day (within a look-back
window), exactly as a coach would enter them, and its prediction is
compared with the time actually run.

Inputs reconstructed from history: 400 PR, most recent 400, 200 PR and
100 PR. Relay splits, special endurance reps and fatigue aren't in public
results, so those parts of the model are not tested here (fatigue is
held at the neutral 3, prediction type is "Current Fitness").

Two simple benchmarks are scored on the same races: "last 400" (predict
the most recent 400 again) and "400 PR". A model that can't beat those
isn't adding value.

Usage:
    python -m racepred.validation.backtest --db data/results.db \
        --out reports/backtest_400_baseline.md
"""

from __future__ import annotations

import argparse
import datetime as dt
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from racepred.db import connect
from racepred.models.baseline_400 import LEGACY_RANGE_HALF_WIDTH, SPEED_100_MULT, SPEED_100_OFFSET, SPEED_200_MULT, SPEED_200_OFFSET, predict_400

# Marks outside these windows are treated as data errors and dropped.
SANE = {"60m": (6.0, 12.0), "100m": (9.5, 20.0), "200m": (19.0, 45.0), "400m": (43.0, 110.0), "800m": (100.0, 240.0)}

# Level bands by prior 400 PR (seconds), per sex: (upper bound, label).
BANDS = {
    "M": [(50.0, "M under 50"), (55.0, "M 50-55"), (60.0, "M 55-60"), (999, "M 60+")],
    "F": [(58.0, "F under 58"), (64.0, "F 58-64"), (70.0, "F 64-70"), (999, "F 70+")],
}


@dataclass
class Case:
    athlete: int
    sex: str | None
    venue: str
    date: str
    actual: float
    pr_400: float | None
    recent_400: float | None
    pr_200: float | None
    pr_100: float | None
    pr_800: float | None = None
    # Prior 400s as (days before the target race, mark, venue type), newest first.
    prior_400s: list[tuple[int, float, str]] = field(default_factory=list)
    athlete_key: str = ""
    predictions: dict[str, float] = field(default_factory=dict)
    range_low: float | None = None
    range_high: float | None = None
    fitted_range: tuple[float, float] | None = None
    measured_range: tuple[float, float] | None = None


DEFAULT_EVENTS = ("100m", "200m", "400m", "800m")


def load_history(conn, events=DEFAULT_EVENTS):
    marks = ", ".join("?" for _ in events)
    rows = conn.execute(
        f"""
        SELECT r.athlete_id, a.source_athlete_id, a.sex, r.event_code, r.event_date, r.mark, m.venue_type,
               r.wind_mps
        FROM result r
        JOIN athlete a ON a.athlete_id = r.athlete_id
        JOIN meet m ON m.meet_id = r.meet_id
        WHERE r.event_code IN ({marks})
          AND r.status = 'ok' AND r.mark IS NOT NULL
          AND r.relay_leg IS NULL AND r.athlete_id IS NOT NULL
          AND m.venue_type IN ('outdoor', 'indoor')
        ORDER BY r.athlete_id, r.event_date
        """,
        tuple(events),
    ).fetchall()
    history = defaultdict(list)
    for r in rows:
        lo, hi = SANE[r["event_code"]]
        if lo <= r["mark"] <= hi:
            history[r["athlete_id"]].append(r)
    return history


def build_cases(history, lookback_days: int) -> list[Case]:
    cases = []
    for athlete, races in history.items():
        for target in races:
            if target["event_code"] != "400m":
                continue
            day = dt.date.fromisoformat(target["event_date"])
            start = (day - dt.timedelta(days=lookback_days)).isoformat()
            prior = [r for r in races if start <= r["event_date"] < target["event_date"]]
            if not prior:
                continue
            by_event = defaultdict(list)
            for r in prior:
                by_event[r["event_code"]].append(r)
            if not (by_event["400m"] or by_event["200m"] or by_event["100m"]):
                continue  # the baseline needs a 100, 200 or 400; keep both models on the same races
            fours = by_event["400m"]
            recent = None
            if fours:
                last_day = max(r["event_date"] for r in fours)
                recent = min(r["mark"] for r in fours if r["event_date"] == last_day)
            cases.append(
                Case(
                    athlete=athlete,
                    sex=target["sex"],
                    venue=target["venue_type"],
                    date=target["event_date"],
                    actual=target["mark"],
                    pr_400=min((r["mark"] for r in fours), default=None),
                    recent_400=recent,
                    pr_200=min((r["mark"] for r in by_event["200m"]), default=None),
                    pr_100=min((r["mark"] for r in by_event["100m"]), default=None),
                    pr_800=min((r["mark"] for r in by_event["800m"]), default=None),
                    prior_400s=sorted(
                        ((day - dt.date.fromisoformat(r["event_date"])).days, r["mark"], r["venue_type"])
                        for r in fours
                    ),
                    athlete_key=str(target["source_athlete_id"]),
                )
            )
    return cases


def score(cases: list[Case]) -> None:
    for c in cases:
        result = predict_400(c.pr_100, c.pr_200, c.pr_400, c.recent_400, None, None, None, 3,
                             "Current Fitness", c.sex if c.sex in ("M", "F") else "M")
        c.predictions["baseline"] = result["prediction"]
        # The original fixed range, kept so the report shows what it achieved.
        c.range_low = result["prediction"] - LEGACY_RANGE_HALF_WIDTH
        c.range_high = result["prediction"] + LEGACY_RANGE_HALF_WIDTH
        c.measured_range = (result["range_low"], result["range_high"])
        if c.recent_400 is not None:
            c.predictions["last 400"] = c.recent_400
            c.predictions["400 PR"] = c.pr_400


def metrics(cases: list[Case], model: str) -> dict | None:
    errors = [c.predictions[model] - c.actual for c in cases if model in c.predictions]
    if not errors:
        return None
    abs_err = [abs(e) for e in errors]
    out = {
        "n": len(errors),
        "athletes": len({c.athlete for c in cases if model in c.predictions}),
        "mae": statistics.fmean(abs_err),
        "median": statistics.median(abs_err),
        "bias": statistics.fmean(errors),
        "within_0.3": sum(e <= 0.3 for e in abs_err) / len(abs_err),
    }
    if model == "baseline":
        inside = [c.range_low <= c.actual <= c.range_high for c in cases]
        out["range_hit"] = sum(inside) / len(inside)
        measured = [c.measured_range[0] <= c.actual <= c.measured_range[1] for c in cases]
        out["measured_hit"] = sum(measured) / len(measured)
    return out


def band(case: Case) -> str | None:
    if case.pr_400 is None or case.sex not in BANDS:
        return None
    for upper, label in BANDS[case.sex]:
        if case.pr_400 < upper:
            return label
    return None


def conversion_check(cases: list[Case]) -> list[tuple]:
    """How far off the 200->400 and 100->400 conversions are, by sex."""
    rows = []
    for sex in ("M", "F"):
        for name, attr, mult, offset in (
            ("200 PR x2 + 5.8", "pr_200", SPEED_200_MULT, SPEED_200_OFFSET),
            ("100 PR x4 + 7.2", "pr_100", SPEED_100_MULT, SPEED_100_OFFSET),
        ):
            # Use each athlete's latest race with that input, to avoid
            # over-weighting athletes who raced a lot.
            latest = {}
            for c in cases:
                if c.sex == sex and getattr(c, attr) is not None:
                    latest[c.athlete] = c
            errs = [getattr(c, attr) * mult + offset - c.actual for c in latest.values()]
            if len(errs) >= 10:
                rows.append((sex, name, len(errs), statistics.fmean(errs),
                             statistics.fmean(abs(e) for e in errs)))
    return rows


def _table(groups: dict[str, list[Case]], models: list[str]) -> list[str]:
    lines = [
        "| Group | Model | Races | Athletes | Avg error (s) | Median (s) | Bias (s) | Within 0.3 s | Inside old ±0.35 range | Inside new measured range |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, group in groups.items():
        for model in models:
            m = metrics(group, model)
            if not m:
                continue
            hit = f"{m['range_hit']:.0%} | {m['measured_hit']:.0%}" if "range_hit" in m else " | "
            lines.append(
                f"| {name} | {model} | {m['n']} | {m['athletes']} | {m['mae']:.2f} | "
                f"{m['median']:.2f} | {m['bias']:+.2f} | {m['within_0.3']:.0%} | {hit} |"
            )
    return lines


def report(cases: list[Case], lookback_days: int, source_note: str) -> str:
    with_400 = [c for c in cases if c.pr_400 is not None]
    speed_only = [c for c in cases if c.pr_400 is None]
    models = ["baseline", "last 400", "400 PR"]

    lines = [
        "# 400m baseline backtest",
        "",
        f"Data: {source_note}",
        f"Look-back window for inputs: {lookback_days} days before each race. "
        "Bias is predicted minus actual, so negative means the model predicts too fast.",
        "",
        "## Overall",
        "",
        *_table({"Has prior 400": with_400, "No prior 400 (100/200 only)": speed_only}, models),
        "",
        "## By sex (has prior 400)",
        "",
        *_table({s: [c for c in with_400 if c.sex == s] for s in ("M", "F")}, models),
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
    lines += _table({b: bands[b] for b in order if b in bands}, models)
    lines += [
        "",
        "## Indoor vs outdoor (has prior 400)",
        "",
        *_table({v: [c for c in with_400 if c.venue == v] for v in ("outdoor", "indoor")}, models),
        "",
        "## Speed conversions on their own",
        "",
        "Each athlete's latest 400 compared with what their 100 or 200 PR converts to. "
        "Positive bias means the conversion predicts slower than they ran.",
        "",
        "| Sex | Conversion | Athletes | Bias (s) | Avg error (s) |",
        "|---|---|---:|---:|---:|",
    ]
    for sex, name, n, bias, mae in conversion_check(cases):
        lines.append(f"| {sex} | {name} | {n} | {bias:+.2f} | {mae:.2f} |")
    lines.append("")
    return "\n".join(lines)


def run(db_path: Path, lookback_days: int = 365) -> tuple[list[Case], str]:
    conn = connect(db_path)
    sources = conn.execute(
        "SELECT name, commercial_use FROM data_source ORDER BY source_id"
    ).fetchall()
    source_note = "; ".join(f"{s['name']} (commercial use: {s['commercial_use']})" for s in sources)
    cases = build_cases(load_history(conn), lookback_days)
    conn.close()
    score(cases)
    return cases, report(cases, lookback_days, source_note)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Backtest the baseline 400m model.")
    parser.add_argument("--db", type=Path, default=Path("data/results.db"))
    parser.add_argument("--lookback-days", type=int, default=365)
    parser.add_argument("--out", type=Path, help="Write the markdown report here")
    args = parser.parse_args(argv)
    _, text = run(args.db, args.lookback_days)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
