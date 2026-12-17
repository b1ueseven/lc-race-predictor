"""Test the app's models on high school season pages, and fit an HS correction.

Reads the de-identified database built by racepred.ingest.athletic_season
and, for every as-timed (not hand-timed or converted) 100/200/400/800/1600 race that has an
earlier race in the same event that season, compares:

* repeat last race (same season)
* repeat season best so far
* the app's current prediction (server.coach_api.predictions.predict_all,
  exactly what the coach app serves, given only the marks before the race,
  including last season's)
* "HS fit": a small linear correction fitted on these HS races. It starts
  from the season best and learns how much weight to give the app's
  prediction, the last race, last season's best and the number of races.
  It is scored by leaving one whole team out at a time, so every number
  is for teams the fit never saw.

Season openers (no earlier race in the event that season) are reported
separately against "repeat last season's best".

Dates inside a season are estimated from race order (see the ingest
module), so cross-event inputs (a 200 helping a 400) are only roughly
in time order; same-event history is exact.

Usage:
    python -m racepred.validation.hs_seasons --db data/hs_athletic.db [--out reports/hs_seasons_v1.md]
"""

from __future__ import annotations

import argparse
import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from racepred.db import connect
from server.coach_api.predictions import MarkIn, predict_all

EVENTS = ("100m", "200m", "400m", "800m", "1600m")
SANE = {"100m": (9.8, 20.0), "200m": (19.5, 40.0), "400m": (44.0, 95.0), "800m": (100.0, 240.0),
        "1500m": (200.0, 500.0), "1600m": (220.0, 600.0), "mile": (220.0, 600.0),
        "300m": (30.0, 70.0), "3200m": (480.0, 1300.0), "3000m": (450.0, 1200.0),
        "2mile": (480.0, 1300.0), "5000m": (800.0, 2000.0)}
HAND_TO_FAT = {"100m": 0.24, "200m": 0.24, "400m": 0.14}
RIDGE = 1.0
MIN_FIT = 30


@dataclass
class Case:
    athlete: str
    team: str
    sex: str
    event: str
    season: int
    actual: float
    last: float | None
    sb: float | None
    prev_best: float | None  # best in the event last season
    n_prior: int
    app: float | None = None
    hs: float | None = None
    extra: dict = field(default_factory=dict)


def load(conn):
    rows = conn.execute(
        """
        SELECT a.source_athlete_id AS athlete, t.source_team_id AS team, a.sex, r.event_code,
               r.event_date, r.mark, r.timing, r.raw_mark
        FROM result r JOIN athlete a USING (athlete_id) JOIN team t ON t.team_id = r.team_id
        WHERE r.source_id = 'athletic.net_manual' AND r.status = 'ok' AND r.mark IS NOT NULL
        ORDER BY a.source_athlete_id, r.event_date
        """
    ).fetchall()
    hist = defaultdict(list)
    info = {}
    for r in rows:
        lo, hi = SANE.get(r["event_code"], (0, 1e9))
        if not lo <= r["mark"] <= hi:
            continue
        info[r["athlete"]] = (r["team"], r["sex"])
        m = MarkIn(dt.date.fromisoformat(r["event_date"]), r["event_code"], r["mark"],
                   hand_timed=r["timing"] == "hand")
        m.converted = (r["raw_mark"] or "").endswith("c")  # Athletic.net converted mark
        hist[r["athlete"]].append(m)
    return hist, info


def _fat(m: MarkIn) -> float:
    return m.mark + HAND_TO_FAT.get(m.event, 0.0) if m.hand_timed else m.mark


def build_cases(hist, info) -> list[Case]:
    cases = []
    for aid, marks in hist.items():
        team, sex = info[aid]
        if sex not in ("M", "F"):
            continue
        for t in marks:
            if t.event not in EVENTS or t.hand_timed or t.converted:
                continue
            season = t.date.year
            prior = [m for m in marks if m.date < t.date]
            same = [m for m in prior if m.event == t.event and m.date.year == season]
            prev = [m for m in prior if m.event == t.event and m.date.year == season - 1]
            if not prior:
                continue
            res = predict_all(prior, [], sex, t.date - dt.timedelta(days=1))
            app = next((p["prediction"] for p in res["predictions"] if p["event"] == t.event), None)
            cases.append(Case(
                aid, team, sex, t.event, season, t.mark,
                last=_fat(max(same, key=lambda m: m.date)) if same else None,
                sb=min(map(_fat, same)) if same else None,
                prev_best=min(map(_fat, prev)) if prev else None,
                n_prior=len(same), app=app,
            ))
    return cases


# ---- HS correction --------------------------------------------------------------

def _features(c: Case) -> list[float]:
    base = c.sb
    has_prev = c.prev_best is not None
    return [
        1.0,
        1.0 if c.sex == "F" else 0.0,
        (c.app - base) if c.app is not None else 0.0,
        c.last - base,
        (c.prev_best - base) if has_prev else 0.0,
        1.0 if has_prev else 0.0,
        min(c.n_prior, 8) / 8,
    ]


def fit(cases: list[Case]) -> np.ndarray | None:
    if len(cases) < MIN_FIT:
        return None
    X = np.array([_features(c) for c in cases])
    y = np.array([c.actual - c.sb for c in cases])
    scale = np.array([c.sb for c in cases])
    # Fit on the share of the season best so 11 s and 5 min races weigh alike.
    Xs, ys = X / scale[:, None], y / scale
    A = Xs.T @ Xs + RIDGE * 1e-4 * np.eye(X.shape[1])
    w = np.linalg.solve(A, Xs.T @ ys)
    # Refit without the worst 2% (DNF-like jogs, typos) once.
    resid = np.abs(Xs @ w - ys)
    keep = resid <= np.quantile(resid, 0.98)
    A = Xs[keep].T @ Xs[keep] + RIDGE * 1e-4 * np.eye(X.shape[1])
    return np.linalg.solve(A, Xs[keep].T @ ys[keep])


def predict_hs(w: np.ndarray, c: Case) -> float:
    return c.sb + float(np.array(_features(c)) @ w)


def cross_validate(cases: list[Case]) -> None:
    """Leave one team out: each team is predicted by a fit on the other teams."""
    by_event = defaultdict(list)
    for c in cases:
        if c.sb is not None:
            by_event[c.event].append(c)
    for event, group in by_event.items():
        teams = sorted({c.team for c in group})
        for team in teams:
            w = fit([c for c in group if c.team != team]) if len(teams) > 1 else None
            for c in group:
                if c.team == team:
                    c.hs = predict_hs(w, c) if w is not None else None


# ---- reporting ------------------------------------------------------------------

def mae(xs):
    xs = [x for x in xs if x is not None]
    return float(np.mean(xs)) if xs else None


def _err(c, key):
    v = getattr(c, key) if key != "avg" else (c.last + c.sb) / 2
    return abs(v - c.actual) if v is not None else None


def _cell(v, ref=None):
    if v is None:
        return "-"
    return f"{v:.2f}" + (" **" if ref is not None and v == ref else "")


def table(cases: list[Case]) -> list[str]:
    out = ["| Event | Sex | Races | Athletes | Repeat last | Repeat best | App now | HS fit | App beats both | HS fit beats both |",
           "|---|---|---:|---:|---:|---:|---:|---:|---|---|"]
    for event in EVENTS:
        for sex in ("M", "F", "all"):
            g = [c for c in cases if c.event == event and c.sb is not None and c.app is not None
                 and (sex == "all" or c.sex == sex)]
            if not g:
                continue
            last, best = mae(_err(c, "last") for c in g), mae(_err(c, "sb") for c in g)
            app = mae(_err(c, "app") for c in g)
            # HS fit is scored only where a fit on other teams existed; compare like with like.
            gh = [c for c in g if c.hs is not None]
            hs = mae(_err(c, "hs") for c in gh) if len(gh) == len(g) else None
            low = min(x for x in (last, best, app, hs) if x is not None)
            hs_verdict = "-" if hs is None else "yes" if hs < min(last, best) else "no"
            out.append(
                f"| {event} | {'boys' if sex == 'M' else 'girls' if sex == 'F' else 'both'} | {len(g)} | "
                f"{len({c.athlete for c in g})} | {_cell(last, low)} | {_cell(best, low)} | {_cell(app, low)} | "
                f"{_cell(hs, low)} | {'yes' if app < min(last, best) else 'no'} | {hs_verdict} |")
    return out


def openers(cases: list[Case]) -> list[str]:
    out = ["| Event | Races | Repeat last season's best | App now |", "|---|---:|---:|---:|"]
    for event in EVENTS:
        g = [c for c in cases if c.event == event and c.sb is None and c.prev_best is not None and c.app is not None]
        if g:
            out.append(f"| {event} | {len(g)} | {mae(abs(c.prev_best - c.actual) for c in g):.2f} | "
                       f"{mae(abs(c.app - c.actual) for c in g):.2f} |")
    return out


def coefficients(cases: list[Case]) -> list[str]:
    names = ["base", "girls", "app - SB", "last - SB", "last season - SB", "has last season", "races so far"]
    out = ["| Event | " + " | ".join(names) + " |", "|---|" + "---:|" * len(names)]
    for event in EVENTS:
        w = fit([c for c in cases if c.event == event and c.sb is not None and c.app is not None])
        if w is not None:
            out.append(f"| {event} | " + " | ".join(f"{x:+.3f}" for x in w) + " |")
    return out


def report(cases: list[Case], n_teams: int) -> str:
    seasons = sorted({c.season for c in cases})
    return "\n".join([
        "# High school season pages: model check",
        "",
        f"{n_teams} teams, seasons {', '.join(map(str, seasons))}. Source: Athletic.net team season pages "
        "copied by hand (commercial use unconfirmed; research only). Athletes are de-identified.",
        "",
        "Average error in seconds on races that had an earlier race in the same event that season "
        "(the bar: beat both 'repeat last race' and 'repeat season best'). Lowest in **bold**. "
        "HS fit is scored on teams it never saw (leave one team out).",
        "",
        *table(cases),
        "",
        "## Season openers",
        "",
        "First race of the season in an event, for athletes who ran it last season.",
        "",
        *openers(cases),
        "",
        "## HS fit weights (fitted on all teams)",
        "",
        "Prediction = season best + sum of (weight x input). Inputs are seconds relative to the season "
        "best; 'base', 'girls' and 'has last season' are in seconds; 'races so far' is per 8 races.",
        "",
        *coefficients(cases),
        "",
        "Caveat: dates inside a season are estimated from race order, so a mark from another event can "
        "land slightly before or after its real date.",
        "",
    ])


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    conn = connect(args.db)
    hist, info = load(conn)
    cases = build_cases(hist, info)
    cross_validate(cases)
    text = report(cases, len({t for t, _ in info.values()}))
    if args.out:
        args.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
