"""Retest the event profile's biggest gap on the high school season pages.

Question: does the event the profile flags as the biggest gap really improve
more next season? Uses the de-identified database built by
racepred.ingest.athletic_season.

Luck: a one-off fast race makes an event look strong and then "decline". So
one race per event is held out. The profile is built from the season's other
races (close to what a coach sees in the app), and the gain is measured from
the held-out race to the average race next season. Events need 3+ races.

Two traps this avoids, both found by running the test on made-up athletes
whose future has nothing to do with their gaps (see simulate):

* Taking each race in turn, or both halves in turn, with events out of step
  makes the flagged event look worse than it is: athletes get faster through a
  season, so when a late race is held out the rest look slow and the held-out
  race looks good. Here every event holds out the same point of the season.
* Comparing bests rewards events raced more often. Here it is one race
  against an average race.

The answer moves with which point of the season is held out, so five points
(first race to last) are used and averaged, and each is also shown.

Gains are percent of the athlete's time. They are also shown after removing
what is normal for the event, sex and grade ("vs peers"), and after also
removing how slow the mark is ("vs equally fast peers"), because slower and
younger athletes improve more in everything, gap or no gap.

Ranges are 95%, from resampling whole athletes (an athlete's rows are related).

Usage:
    python -m racepred.validation.profile_hs_check --db data/hs_athletic.db [--out reports/event_profile_hs_v2.md]
"""

from __future__ import annotations

import argparse
import datetime as dt
from collections import defaultdict
from pathlib import Path

import numpy as np

from racepred.db import connect
from racepred.insight import profile
from racepred.models.fitted_middle import FAMILY_OF, to_family
from racepred.validation import profile_check as pc
from racepred.validation.hs_seasons import HAND_TO_FAT, SANE

EVENTS = profile.EVENTS
BOOT = 2000
POINTS = (0.0, 0.25, 0.5, 0.75, 1.0)  # how far through the season the held-out race is

READING = [
    "## Reading (2026-12-22 run)", "",
    "* The link is real but small. The first test's +0.29 does not hold up; on far more athletes it is under +0.1.",
    "* A flagged event improves about half a percentage point more than the athlete's other events: roughly "
    "0.07 s on a 12.5 s 100, or 1.5 s on a 5:00 1600. That is far too small to forecast one athlete.",
    "* Most of it is not special to the profile. Slower marks improve more, gap or no gap: against equally fast "
    "peers the extra gain is within the range of zero, and simply picking the event where the athlete ranks "
    "lowest does about as well.",
    "* A bigger gap did not mean a bigger gain, and there are too few flagged 400s to judge that event alone.",
    "* This follows what athletes did next, not what they trained. It cannot say whether working on the flagged "
    "event would help. It only covers athletes who raced two events 3+ times and came back for them.", ""]


def load(conn):
    """Track rows (athlete, sex, event, date, mark), grade by (athlete, year), team by athlete.

    Marks Athletic.net converted are dropped, hand times get the usual adjustment,
    and athletes whose grades don't line up across seasons are dropped (likely two
    kids with one name).
    """
    rows, grade, team, born = [], {}, {}, defaultdict(set)
    for aid, sex, tid, code, day, mark, timing, raw, g in conn.execute(
        """SELECT a.source_athlete_id, a.sex, t.source_team_id, r.event_code, r.event_date, r.mark,
                  r.timing, r.raw_mark, r.grade
           FROM result r JOIN athlete a USING (athlete_id) JOIN team t ON t.team_id = r.team_id
           WHERE r.source_id = 'athletic.net_manual' AND r.status = 'ok' AND r.mark IS NOT NULL
             AND r.event_code NOT LIKE 'xc:%' ORDER BY r.result_id"""):
        day = dt.date.fromisoformat(day)
        if g:
            grade[(aid, day.year)] = int(g)
            born[aid].add(day.year - int(g))
        lo, hi = SANE.get(code, (0, 1e9))
        if (raw or "").endswith("c") or not lo <= mark <= hi or sex not in ("M", "F"):
            continue
        if timing == "hand":
            mark += HAND_TO_FAT.get(code, 0.0)
        event = code.removesuffix("m")
        if event not in EVENTS:
            if code not in FAMILY_OF:
                continue
            event, mark = to_family(code, mark)
        team[aid] = tid
        rows.append((aid, sex, event, day, mark))
    mixed = {a for a, b in born.items() if len(b) > 1}
    return [r for r in rows if r[0] not in mixed], grade, team


def build(rows, grade):
    """One record per athlete-season, held-out point and event raced again next season."""
    races, sex = pc.season_races(rows)
    seasons = defaultdict(dict)
    for (a, y, e), rs in races.items():
        seasons[(a, y)][e] = [m for _, m in sorted(rs, key=lambda r: r[0])]
    out = []
    for point in POINTS:
        recs = []
        for (a, y), by_event in seasons.items():
            nxt = seasons.get((a, y + 1))
            usable = {e: rs for e, rs in by_event.items() if len(rs) >= 3}
            if not nxt or len(usable) < 2:
                continue
            held = {e: round(point * (len(rs) - 1)) for e, rs in usable.items()}
            seen = {e: min(rs[:held[e]] + rs[held[e] + 1:]) for e, rs in usable.items()}
            prof = profile.event_profile(seen, sex[a])
            again = [r for r in prof["events"] if r["event"] in nxt]
            if len(again) < 2:
                continue
            for r in again:
                e = r["event"]
                base = usable[e][held[e]]
                recs.append({"athlete": a, "season": (a, y), "group": (a, y, point), "point": point,
                             "event": e, "sex": sex[a], "grade": grade.get((a, y), 0), "mark": seen[e],
                             "gap": r["spreads"], "flag": e == prof["biggest_gap"],
                             "gain": 100 * (base - float(np.mean(nxt[e]))) / base})
        if not recs:
            continue
        gain = np.array([r["gain"] for r in recs])
        off = np.abs(gain - np.median(gain))
        limit = np.quantile(off, 0.99)  # drop jogs and typos
        out += adjust([r for r, o in zip(recs, off) if o <= limit])
    return out


def adjust(recs):
    """Add gains relative to peers, and each mark's standing among peers (slower = higher)."""
    y = np.array([r["gain"] for r in recs])
    cells = defaultdict(list)
    for i, r in enumerate(recs):
        cells[(r["event"], r["sex"])].append(i)
    slow, cols, level = np.zeros(len(recs)), [], []
    for idx in cells.values():
        lm = np.log([recs[i]["mark"] for i in idx])
        slow[idx] = (lm - lm.mean()) / (lm.std() or 1)
        on = np.zeros(len(recs))
        on[idx] = 1
        cols.append(on)
        level.append(on * slow)
    cols += [np.array([float(r["grade"] == g) for r in recs]) for g in (9, 10, 11)]
    for key, X in (("vs_peers", np.array(cols).T), ("vs_level", np.array(cols + level).T)):
        resid = y - X @ np.linalg.lstsq(X, y, rcond=None)[0]
        for r, v in zip(recs, resid):
            r[key] = float(v)
    for r, s in zip(recs, slow):
        r["slow"] = float(s)
    return recs


def _groups(recs):
    g = defaultdict(list)
    for r in recs:
        g[r["group"]].append(r)
    return g.values()


def mean_ci(pairs, seed=0):
    """Mean of (athlete, value) pairs with a 95% range from resampling athletes."""
    tot = defaultdict(lambda: [0.0, 0])
    for a, v in pairs:
        tot[a][0] += v
        tot[a][1] += 1
    t = np.array(list(tot.values()))
    pick = np.random.default_rng(seed).integers(0, len(t), (BOOT, len(t)))
    s = t[pick].sum(axis=1)
    lo, hi = np.percentile(s[:, 0] / s[:, 1], [2.5, 97.5])
    return t[:, 0].sum() / t[:, 1].sum(), lo, hi


def corr_ci(recs, key, seed=0):
    ids = {a: i for i, a in enumerate(dict.fromkeys(r["athlete"] for r in recs))}
    M = np.zeros((len(ids), 6))
    for r in recs:
        g, v = r["gap"], r[key]
        M[ids[r["athlete"]]] += (1, g, v, g * g, v * v, g * v)

    def corr(s):
        n, g, v, gg, vv, gv = s.T
        return (n * gv - g * v) / np.sqrt((n * gg - g * g) * (n * vv - v * v))

    pick = np.random.default_rng(seed).integers(0, len(M), (BOOT, len(M)))
    lo, hi = np.percentile(corr(M[pick].sum(axis=1)), [2.5, 97.5])
    return float(corr(M.sum(axis=0)[None])[0]), lo, hi


def chosen_minus_rest(recs, key, choose):
    """Gain of the chosen event minus the same athlete's other events, one value per group."""
    out = []
    for g in _groups(recs):
        i = choose(g)
        if i is not None:
            rest = [r[key] for j, r in enumerate(g) if j != i]
            if rest:
                out.append((g[0]["athlete"], g[i][key] - sum(rest) / len(rest)))
    return out


def flagged(g, at=0.0):
    return next((i for i, r in enumerate(g) if r["flag"] and r["gap"] >= at), None)


def weakest(g):
    """Simple rival rule: the event where the athlete ranks lowest among peers (no profile)."""
    return max(range(len(g)), key=lambda i: g[i]["slow"]) if len(g) > 1 else None


def weakest_when_flagged(g):
    return weakest(g) if flagged(g) is not None else None


def hits(recs, key, choose):
    """(share of groups where the chosen event improved most) minus chance, and both parts."""
    hit, luck = [], []
    for g in _groups(recs):
        i = choose(g)
        if i is not None and len(g) > 1:
            a = g[0]["athlete"]
            hit.append((a, float(max(range(len(g)), key=lambda j: g[j][key]) == i)))
            luck.append((a, 1 / len(g)))
    return hit, luck


def _fmt(c, unit="", d=2):
    return f"{c[0]:+.{d}f}{unit} ({c[1]:+.{d}f} to {c[2]:+.{d}f})"


def flag_repeat(rows):
    """How often two halves of the same season flag the same event (when the first flags one)."""
    races, sex = pc.season_races(rows)
    seasons = defaultdict(dict)
    for (a, y, e), rs in races.items():
        if len(rs) >= 2:
            seasons[(a, y)][e] = [m for _, m in sorted(rs, key=lambda r: r[0])]
    same = []
    for (a, _), by_event in seasons.items():
        half = [profile.event_profile({e: min(rs[k::2]) for e, rs in by_event.items()}, sex[a])["biggest_gap"]
                for k in (0, 1)]
        same += [(a, float(one == two)) for one, two in (half, half[::-1]) if one]
    return same


def simulate(rows, seed, effect):
    """Made-up athletes on the real race schedule: 3% faster over each season, noisy
    races, about 2% gain a year, plus `effect` percent a year for each spread of gap."""
    rng = np.random.default_rng(seed)
    races, sex = pc.season_races(rows)
    years, ability = defaultdict(dict), defaultdict(dict)
    for (a, y, e), rs in races.items():
        years[(a, e)][y] = sorted(d for d, _ in rs)
    for a, e in years:
        ability[a][e] = float(np.median([m for _, m in races[(a, min(years[(a, e)]), e)]]))
    out = []
    for (a, e), by_year in years.items():
        exp = profile.expected_time(e, ability[a], sex[a])
        gap = (ability[a][e] - exp[0]) / exp[1] if exp else 0.0
        level = ability[a][e]
        for i, y in enumerate(sorted(by_year)):
            if i:
                level *= 1 - (0.02 + effect * gap / 100 + rng.normal(0, 0.02))
            days = by_year[y]
            for j, d in enumerate(days):
                mark = level * (1.015 - 0.03 * j / max(1, len(days) - 1)) * (1 + abs(rng.normal(0, 0.025)))
                out.append((a, sex[a], e, d, mark))
    return out


def calibration(rows, grade, runs=10):
    """Mean result of the main test on made-up athletes, for no effect and a known one."""
    out = {}
    for effect in (0.0, 0.5):
        vals = [np.mean([v for _, v in chosen_minus_rest(build(simulate(rows, s, effect), grade), "vs_peers", flagged)])
                for s in range(runs)]
        out[effect] = (float(np.mean(vals)), float(np.std(vals)))
    return out


def section(title, recs):
    fl = [r for r in recs if r["flag"]]
    lines = [f"## {title}", "",
             f"{len({r['season'] for r in recs})} athlete-seasons from {len({r['athlete'] for r in recs})} athletes "
             f"had two or more usable events in back-to-back seasons; {len({r['season'] for r in fl})} athlete-seasons "
             f"({len({r['athlete'] for r in fl})} athletes) had a flagged event.", "",
             "| | Raw | vs peers | vs equally fast peers |", "|---|---:|---:|---:|"]
    keys = ("gain", "vs_peers", "vs_level")
    lines.append("| Correlation, gap and gain | " + " | ".join(_fmt(corr_ci(recs, k)) for k in keys) + " |")
    for name, rule in (("Flagged event minus own other events", flagged),
                       ("... gap of 1.5+ spreads", lambda g: flagged(g, 1.5)),
                       ("Same athletes, simple rule instead: lowest-ranked event", weakest_when_flagged)):
        lines.append(f"| {name} | " + " | ".join(
            _fmt(mean_ci(chosen_minus_rest(recs, k, rule)), " pts") for k in keys) + " |")
    hit, luck = hits(recs, "gain", flagged)
    h, c = mean_ci(hit), mean_ci(luck)
    own = mean_ci([(r["athlete"], r["gain"]) for r in fl])
    lines += ["", f"The flagged event was the athlete's most improved {100 * h[0]:.0f}% of the time "
              f"({100 * h[1]:.0f} to {100 * h[2]:.0f}%); picking an event at random would score "
              f"{100 * c[0]:.0f}%. Flagged events gained {own[0]:.1f}% on average.", ""]
    return lines


def by_event(recs):
    lines = ["| Flagged event | Athlete-seasons | Extra gain over own other events, vs peers |", "|---|---:|---:|"]
    for e in EVENTS:
        def rule(g, e=e):
            i = flagged(g)
            return i if i is not None and g[i]["event"] == e else None
        n = len({r["season"] for r in recs if r["flag"] and r["event"] == e})
        if n >= 20:
            lines.append(f"| {e} | {n} | {_fmt(mean_ci(chosen_minus_rest(recs, 'vs_peers', rule)), ' pts')} |")
    return lines


def report(rows, grade, team):
    races, sex = pc.season_races(rows)
    old = pc.split_pairs(races, pc.season_bests(races, sex))
    recs_old = []
    for e, gap, imp, a in old:
        # same measure as the first test: both in typical spreads
        spread = min(f[2] for f in profile._fits()[sex[a]][e].values())
        recs_old.append({"athlete": a, "event": e, "gap": gap / spread, "gain": imp / spread})
    sprint = [r for r in recs_old if r["event"] in ("100", "200", "400")]
    recs = build(rows, grade)
    rep = mean_ci(flag_repeat(rows))
    without = [np.mean([v for _, v in chosen_minus_rest([r for r in recs if team[r["athlete"]] != t], "vs_peers", flagged)])
               for t in sorted(set(team.values()))]
    cal = calibration(rows, grade)
    lines = ["# Event profile: high school retest (v2)", "",
             "Does the event the profile flags as the biggest gap improve more next season? "
             f"{len({r[0] for r in rows})} athletes, {len(rows)} track races, {len(set(team.values()))} teams, "
             "2023-2026. Gains are percent of the athlete's time; brackets are 95% ranges.", "",
             "## First test repeated", "",
             "Same method as reports/event_profile_v1.md, which found +0.29 on 65 athlete-season-events "
             "from 29 athletes (100/200/400).", "",
             "| Events | Athlete-season-events | Athletes | Correlation |", "|---|---:|---:|---:|"]
    for name, rs in (("100, 200, 400", sprint), ("All", recs_old)):
        lines.append(f"| {name} | {len(rs) // 2} | {len({r['athlete'] for r in rs})} | {_fmt(corr_ci(rs, 'gain'))} |")
    lines += ["", *section("Main test: one race per event held out", recs),
              "By which race was held out (flagged event minus own other events, vs peers):", "",
              "| Held-out race | Extra gain |", "|---|---:|"]
    for point, name in zip(POINTS, ("First", "A quarter in", "Middle", "Three quarters in", "Last")):
        lines.append(f"| {name} | " + _fmt(mean_ci(chosen_minus_rest(
            [r for r in recs if r["point"] == point], "vs_peers", flagged)), " pts") + " |")
    lines += ["", "Check of the test itself on made-up athletes (10 runs each): with no real effect it reports "
              f"{cal[0.0][0]:+.2f} pts (run-to-run {cal[0.0][1]:.2f}); with a real effect of 0.5% per spread, "
              f"{cal[0.5][0]:+.2f} pts (run-to-run {cal[0.5][1]:.2f}).", "",
              f"Leaving out one team at a time, the extra gain stays between {min(without):+.2f} and "
              f"{max(without):+.2f} pts.", "",
              "## By flagged event (20+ athlete-seasons)", "", *by_event(recs), "",
              "## How steady is the flag?", "",
              f"When one half of a season's races flags an event, the other half flags the same one "
              f"{100 * rep[0]:.0f}% of the time ({100 * rep[1]:.0f} to {100 * rep[2]:.0f}%).", "", *READING]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Retest the event profile on high school seasons.")
    parser.add_argument("--db", type=Path, default=Path("data/hs_athletic.db"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    text = report(*load(connect(args.db)))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
