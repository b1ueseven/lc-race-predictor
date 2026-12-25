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
separately against "repeat last season's best", with an "opener fit" that
starts from last season's best (or, for runners with no track history, from
their cross country time) and learns how much last fall's cross country
should move the spring prediction.

Cross country (Results Grid pages, real meet dates) feeds the 800 and 1600:
the best 5K/6K/8K of the most recent fall, converted to the target distance
with time x (distance ratio)^1.07, and its change from the fall before
(growth). The fits learn how much weight a newer XC race gets against older
track marks.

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
from racepred.models import hs_middle
from server.coach_api.predictions import LOOKBACK_DAYS, MarkIn, predict_all

EVENTS = ("100m", "200m", "400m", "800m", "1600m")
SANE = {"100m": (9.8, 20.0), "200m": (19.5, 40.0), "400m": (44.0, 95.0), "800m": (100.0, 240.0),
        "1500m": (200.0, 500.0), "1600m": (220.0, 600.0), "mile": (220.0, 600.0),
        "300m": (30.0, 70.0), "3200m": (480.0, 1300.0), "3000m": (450.0, 1200.0),
        "2mile": (480.0, 1300.0), "5000m": (800.0, 2000.0)}
HAND_TO_FAT = {"100m": 0.24, "200m": 0.24, "400m": 0.14}
XC_EVENTS = {"xc:5000m": (5000.0, (800.0, 2400.0)), "xc:6000m": (6000.0, (1000.0, 2900.0)),
             "xc:8000m": (8000.0, (1300.0, 3800.0))}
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
    xc: float | None = None  # best XC of the most recent fall, as a target-distance time
    xc_growth: float | None = None  # change in that from the fall before (negative = faster)
    opener: float | None = None  # opener fit (leave one team out)
    n_year: int = 0  # races in the event in the year before
    app_range: tuple[float, float] | None = None  # the app's range around `app`
    extra: dict = field(default_factory=dict)


def usable(code: str, mark: float) -> bool:
    """A believable time in an event the fits can use. Cross country codes start with "xc:"."""
    if code.startswith("xc:"):
        if code not in XC_EVENTS:
            return False  # short frosh/JV courses: not comparable yet
        lo, hi = XC_EVENTS[code][1]
    elif code in SANE:
        lo, hi = SANE[code]
    else:
        return False
    return lo <= mark <= hi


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
        code = r["event_code"]
        if not usable(code, r["mark"]):
            continue
        info.setdefault(r["athlete"], (r["team"], r["sex"]))
        m = MarkIn(dt.date.fromisoformat(r["event_date"]), code.removeprefix("xc:"), r["mark"],
                   venue="xc" if code.startswith("xc:") else "outdoor", hand_timed=r["timing"] == "hand")
        m.converted = (r["raw_mark"] or "").endswith("c")  # Athletic.net converted mark
        hist[r["athlete"]].append(m)
    return hist, info


def _fat(m: MarkIn) -> float:
    return m.mark + HAND_TO_FAT.get(m.event, 0.0) if m.hand_timed else m.mark


def _xc_inputs(prior: list[MarkIn], target: str, day: dt.date) -> tuple[float | None, float | None]:
    return hs_middle.xc_inputs([(m.date, m.event, m.mark) for m in prior if m.venue == "xc"], target, day)


def build_cases(hist, info) -> list[Case]:
    cases = []
    for aid, marks in hist.items():
        team, sex = info[aid]
        if sex not in ("M", "F"):
            continue
        for t in marks:
            if t.venue == "xc" or t.event not in EVENTS or t.hand_timed or t.converted:
                continue
            season = t.date.year
            prior = [m for m in marks if m.date < t.date]
            track = [m for m in prior if m.venue != "xc"]
            same = [m for m in track if m.event == t.event and m.date.year == season]
            prev = [m for m in track if m.event == t.event and m.date.year == season - 1]
            if not prior:
                continue
            res = predict_all(prior, [], sex, t.date - dt.timedelta(days=1), hs_adjust=False)
            got = next((p for p in res["predictions"] if p["event"] == t.event), None)
            app = got["prediction"] if got else None
            xc, growth = _xc_inputs(prior, t.event, t.date)
            cases.append(Case(
                aid, team, sex, t.event, season, t.mark,
                last=_fat(max(same, key=lambda m: m.date)) if same else None,
                sb=min(map(_fat, same)) if same else None,
                prev_best=min(map(_fat, prev)) if prev else None,
                n_prior=len(same), app=app, xc=xc, xc_growth=growth,
                n_year=sum(m.event == t.event and (t.date - m.date).days <= LOOKBACK_DAYS for m in track),
                app_range=(got["range_low"], got["range_high"]) if got else None,
            ))
    return cases


# ---- HS correction --------------------------------------------------------------

def _features(c: Case) -> list[float]:
    return hs_middle.inseason_features(c.sex, c.sb, c.app, c.last, c.prev_best, c.n_prior, c.xc, c.xc_growth)


def opener_base(c: Case) -> float | None:
    return hs_middle.opener_base(c.prev_best, c.xc)


def _opener_features(c: Case) -> list[float]:
    return hs_middle.opener_features(c.sex, c.app, c.prev_best, c.xc, c.xc_growth)


def fit(cases: list[Case], features=None, base=None) -> np.ndarray | None:
    features = features or _features
    base = base or (lambda c: c.sb)
    if len(cases) < MIN_FIT:
        return None
    X = np.array([features(c) for c in cases])
    y = np.array([c.actual - base(c) for c in cases])
    scale = np.array([base(c) for c in cases])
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


def predict_opener(w: np.ndarray, c: Case) -> float:
    return opener_base(c) + float(np.array(_opener_features(c)) @ w)


def _is_opener(c: Case) -> bool:
    return c.sb is None and opener_base(c) is not None and c.app is not None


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
    by_event = defaultdict(list)
    for c in cases:
        if _is_opener(c):
            by_event[c.event].append(c)
    for event, group in by_event.items():
        teams = sorted({c.team for c in group})
        for team in teams:
            w = (fit([c for c in group if c.team != team], _opener_features, opener_base)
                 if len(teams) > 1 else None)
            for c in group:
                if c.team == team:
                    c.opener = predict_opener(w, c) if w is not None else None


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
    out = ["| Event | Runners | Races | Repeat last season's best | App now | Opener fit |",
           "|---|---|---:|---:|---:|---:|"]
    groups = (("all with last season", lambda c: c.prev_best is not None),
              ("with last fall's XC", lambda c: c.prev_best is not None and c.xc is not None),
              ("XC only, no track last year", lambda c: c.prev_best is None))
    for event in EVENTS:
        for label, keep in groups:
            g = [c for c in cases if c.event == event and _is_opener(c) and keep(c)]
            if not g:
                continue
            gh = [c for c in g if c.opener is not None]
            rep_best = mae(abs(c.prev_best - c.actual) for c in g) if g[0].prev_best is not None else None
            out.append(f"| {event} | {label} | {len(g)} | {_cell(rep_best)} | "
                       f"{mae(abs(c.app - c.actual) for c in g):.2f} | "
                       f"{_cell(mae(abs(c.opener - c.actual) for c in gh) if len(gh) == len(g) else None)} |")
    return out


def coefficients(cases: list[Case]) -> list[str]:
    names = ["base", "girls", "app - SB", "last - SB", "last season - SB", "has last season", "races so far",
             "has XC", "XC - SB", "XC growth"]
    out = ["| Event | " + " | ".join(names) + " |", "|---|" + "---:|" * len(names)]
    for event in EVENTS:
        w = fit([c for c in cases if c.event == event and c.sb is not None and c.app is not None])
        if w is not None:
            out.append(f"| {event} | " + " | ".join(f"{x:+.3f}" for x in w) + " |")
    names = ["base", "girls", "app - base", "XC only", "has XC", "XC - base", "XC growth"]
    out += ["", "Opener fit (base = last season's best, else the XC time):", "",
            "| Event | " + " | ".join(names) + " |", "|---|" + "---:|" * len(names)]
    for event in EVENTS:
        w = fit([c for c in cases if c.event == event and _is_opener(c)], _opener_features, opener_base)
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
        "First race of the season in an event, for athletes who ran it last season or ran cross "
        "country last fall. The opener fit is scored leave one team out.",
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


def export_weights(cases: list[Case], path: Path) -> None:
    """Weights for the app's HS correction (racepred.models.hs_middle), fitted on all teams."""
    import json
    out = {}
    for event in EVENTS:
        w_in = fit([c for c in cases if c.event == event and c.sb is not None and c.app is not None])
        w_op = fit([c for c in cases if c.event == event and _is_opener(c)], _opener_features, opener_base) if event in hs_middle.EVENTS else None
        out[event] = {k: [round(float(x), 6) for x in w]
                      for k, w in (("in_season", w_in), ("opener", w_op)) if w is not None}
    out["_note"] = (f"Fitted on {len({c.team for c in cases})} high school teams' de-identified results "
                    f"({len(cases)} races); see reports/hs_seasons_v1.md.")
    path.write_text(json.dumps(out, indent=1) + "\n")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--weights-out", type=Path, help="write the app's 800/1600 weights here")
    args = ap.parse_args(argv)
    conn = connect(args.db)
    hist, info = load(conn)
    cases = build_cases(hist, info)
    cross_validate(cases)
    text = report(cases, len({t for t, _ in info.values()}))
    if args.out:
        args.out.write_text(text)
    if args.weights_out:
        export_weights(cases, args.weights_out)
    print(text)


if __name__ == "__main__":
    main()
