"""Check rules for calling an athlete Improving, Flat or Declining on real high school seasons.

After every race from an athlete's third in an event that season, each rule
gives a label from the races so far. The rest of the season then shows how
well the label held up:

* faster season best later: did they go on to beat their season best? A
  Declining label that is followed by a new season best most of the time is
  telling the coach the wrong thing.
* flips: how often the label changed with the next race, and how often it went
  straight from Improving to Declining or back.

Dates on these pages are estimated, but the order of an athlete's races in an
event is exact, and order is all the rules use.

Usage (the database comes from racepred.ingest.athletic_season):
    python -m racepred.validation.trend_rules --db data/hs_athletic.db [--out reports/trend_rules_v1.md]
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from racepred.db import connect
from racepred.validation.hs_seasons import _fat, load
from server.coach_api.trends import RECENT_RACES, TREND_PCT, direction

LABELS = ("improving", "flat", "declining")


def label(new: float, base: float) -> str:
    pct = round((new - base) / base * 100, 1)
    return "improving" if pct <= -TREND_PCT else "declining" if pct >= TREND_PCT else "flat"


def lately(times: list[float]) -> int:
    return min(RECENT_RACES, len(times) - 1)


# Each rule: (this season's times so far, best before the season or None) -> label
RULES = {
    "Season best vs. pre-season best (the old rule)": lambda t, p: label(min(t), p or t[0]),
    "Best of last 3 vs. best before those": lambda t, p: label(min(t[-lately(t):]), min(t[:-lately(t)])),
    "The same, but Flat when the latest race is the fastest of the 3 (chosen)": lambda t, p: direction(t)[0],
    "Best of last 2 vs. best before those": lambda t, p: label(min(t[-2:]), min(t[:-2])),
    "Average of last 2 vs. average before those": lambda t, p: label(mean(t[-2:]), mean(t[:-2])),
    "Last race vs. average before it": lambda t, p: label(t[-1], mean(t[:-1])),
}


def seasons(hist) -> dict[tuple, list[float]]:
    """(athlete, event, year) -> times in race order. Cross country and converted marks are left out."""
    out = defaultdict(list)
    for athlete, marks in hist.items():
        for m in marks:
            if m.venue != "xc" and not m.converted:
                out[(athlete, m.event, m.date.year)].append(_fat(m))
    return dict(out)


def before(all_seasons: dict[tuple, list[float]], key: tuple) -> float | None:
    athlete, event, year = key
    return min((min(all_seasons[k]) for y in range(year - 4, year) if (k := (athlete, event, y)) in all_seasons),
               default=None)


def score(all_seasons: dict[tuple, list[float]], rule) -> dict:
    later = defaultdict(list)
    steps = flips = opposite = 0
    for key, times in all_seasons.items():
        pre, last = before(all_seasons, key), None
        for n in range(3, len(times) + 1):
            now = rule(times[:n], pre)
            if last:
                steps += 1
                flips += now != last
                opposite += {now, last} == {"improving", "declining"}
            last = now
            if n < len(times):
                later[now].append(min(times[n:]) < min(times[:n]))
    total = sum(map(len, later.values()))
    return {"checks": total, "flips": flips / max(steps, 1), "opposite": opposite / max(steps, 1),
            **{k: (len(later[k]) / max(total, 1), mean(later[k]) if later[k] else None) for k in LABELS}}


def behind(all_seasons: dict[tuple, list[float]]) -> dict[str, dict]:
    """Athletes at least TREND_PCT behind their pre-season best (all "Declining" before), split by the new trend."""
    rows = defaultdict(list)
    for key, times in all_seasons.items():
        pre = before(all_seasons, key)
        if pre is None:
            continue
        for n in range(3, len(times)):
            if label(min(times[:n]), pre) == "declining":
                rows[direction(times[:n])[0]].append((min(times[n:]) < min(times[:n]), (min(times) - pre) / pre * 100))
    return {k: {"n": len(v), "faster": mean(x[0] for x in v), "gap": median(x[1] for x in v)} for k, v in rows.items()}


def early(all_seasons: dict[tuple, list[float]]) -> list[dict]:
    """How well a label holds up when it is an athlete's first (two races), and after the third and fourth."""
    out = []
    for n in (2, 3, 4):
        rows = defaultdict(list)
        for times in all_seasons.values():
            if len(times) > n:
                rows[direction(times[:n])[0]].append((direction(times[:n + 1])[0], min(times[n:]) < min(times[:n])))
        total = sum(map(len, rows.values()))
        out += [{"races": n, "label": k, "n": len(v), "share": len(v) / total, "kept": mean(x[0] == k for x in v),
                 "opposite": mean({x[0], k} == {"improving", "declining"} for x in v),
                 "faster": mean(x[1] for x in v)} for k in LABELS if (v := rows[k])]
    return out


def report(all_seasons: dict[tuple, list[float]]) -> str:
    pct = lambda x: "" if x is None else f"{x:.0%}"  # noqa: E731
    lines = ["# Which rule for Improving, Flat and Declining?", "",
             "Made by `python -m racepred.validation.trend_rules`. High school track seasons from 10 teams, 2023-2026: "
             f"{sum(map(len, all_seasons.values())):,} races, {sum(len(t) >= 3 for t in all_seasons.values()):,} "
             "seasons with 3+ races in an event. See the module for the method.", "",
             "Each cell is the share of checks with that label, then how often a faster season best came later.", "",
             "| Rule | Improving | Flat | Declining | Label changed next race | Straight to the opposite |",
             "|---|---|---|---|---|---|"]
    for name, rule in RULES.items():
        s = score(all_seasons, rule)
        cells = " | ".join(f"{pct(s[k][0])}, then faster {pct(s[k][1])}" for k in LABELS)
        lines.append(f"| {name} | {cells} | {pct(s['flips'])} | {pct(s['opposite'])} |")
    split = behind(all_seasons)
    total = sum(v["n"] for v in split.values())
    lines += ["", "## Athletes behind their pre-season best", "",
              f"The old rule called all {total:,} of these Declining. By their last few races:", "",
              "| Trend now | Checks | Faster season best later | Season's final gap to the pre-season best |", "|---|---|---|---|"]
    lines += [f"| {k.title()} | {split[k]['n']:,} ({split[k]['n'] / total:.0%}) | {pct(split[k]['faster'])} | {split[k]['gap']:+.1f}% |"
              for k in LABELS if k in split]
    lines += ["", "## Starting at two races", "",
              "The app's rule for athletes with exactly this many races so far, among those who raced the event again. With two "
              "races it's the second against the first.", "",
              "| Races so far | Trend | Athletes | Same trend after the next race | Straight to the opposite | Faster season best later |",
              "|---|---|---|---|---|---|"]
    lines += [f"| {r['races']} | {r['label'].title()} | {r['n']:,} ({pct(r['share'])}) | {pct(r['kept'])} | {pct(r['opposite'])} | {pct(r['faster'])} |"
              for r in early(all_seasons)]
    lines += ["", "## Reading this", "",
              "* Under the old rule, athletes called Declining went on to run a faster season best more often than anyone else. "
              "The word was wrong most of the time, because high schoolers usually get faster through a season.",
              "* The chosen rule goes straight from Improving to Declining or back least often of the rules that look at recent races, one bad race can't make anyone with three or more races Declining, and neither can an athlete be Declining while they're getting faster again.",
              "* Trends start at two races because many athletes race an event only two or three times before the end of a season (the "
              "coach's decision). An early Declining is weak: most are gone after the third race. An early Improving can't be undone by "
              "the third race, because of how the rule compares races, so its 100% says nothing about reliability.",
              "* A trend describes the last few races. It is only a weak sign of what comes next: athletes called Declining still "
              "beat their season best later about half the time, and among athletes behind their pre-season best the trend "
              "doesn't tell who will catch up. The app shouldn't present it as a forecast."]
    return "\n".join(lines) + "\n"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    text = report(seasons(load(connect(args.db))[0]))
    if args.out:
        args.out.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
