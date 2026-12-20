"""Measure how much faster high school relays run than the sum of their legs' open season bests.

For every relay crew on the Athletic.net team season pages (raw files in
the project's data/athletic-seasons/raw folder, the same pages as
hs_seasons.py), when all four runners have an as-timed season best in the
leg distance that season:

    gain per leg = (sum of the four open season bests - crew's season best) / 3

Divided by 3 because only legs 2-4 get a running start. Positive means the
relay ran faster than the open marks add up to. This is the default the
meet planner takes off legs 2-4 (server/coach_api/meets.py RUNNING_START).

Reported three ways: every crew; crews that raced together 2+ times (a
one-off crew's single race is a noisier season best than four open bests
taken over a season); each team's fastest crew per season (the A team).
Hand-timed relay marks and converted open marks are left out. Prints no
names.

Run: python -m racepred.validation.relay_gain --raw <raw folder> [--out reports/relay_gain_v1.md]
"""

from __future__ import annotations

import argparse
import re
import statistics as st
from pathlib import Path

from racepred.ingest import athletic_season as A
from racepred.marks import parse_time

LEG = {"4x100": "100m", "4x200": "200m", "4x400": "400m", "4x800": "800m"}
_RELAY = re.compile(r"^4x(100|200|400|800)\s+relay\s*$", re.I)
_MARKS = re.compile(r"^\s*(\d{1,2}:)?\d{1,2}\.\d{1,2}[hH]?(\s+(\d{1,2}:)?\d{1,2}\.\d{1,2}[hH]?)*\s*$")


def _seasons(text: str) -> list[tuple[int, list[str]]]:
    chunks: list[tuple[int | None, list[str]]] = [(None, [])]
    for line in text.replace("\r\n", "\n").split("\n"):
        m = A._SEASON_HEADER.match(line)
        if m:
            chunks.append((0 if (m.group(2) or "").lower() == "indoor" else int(m.group(1)), []))
        else:
            chunks[-1][1].append(line)
    return [(y, body) for y, body in chunks if y]


def relay_crews(body: list[str]) -> list[list]:
    """[relay, [4 names], crew season best (s), races] for each crew on a season page."""
    out: list[list] = []
    ev, names = None, []
    for raw in body:
        line = raw.strip()
        if not line:
            continue
        m = _RELAY.match(line)
        if m:
            ev, names = "4x" + m.group(1), []
            continue
        if ev is None or line.lower().startswith("team members"):
            continue
        if _MARKS.match(line):
            toks = line.split()
            if len(names) >= 4 and len(toks) >= 2:  # "PB SB" line closes the crew
                if not toks[1].lower().endswith("h"):
                    try:
                        out.append([ev, names[-4:], parse_time(toks[1]), 0])
                    except ValueError:
                        pass
                names = []
            elif len(toks) == 1 and out and not names:
                out[-1][3] += 1  # one of the crew's races
            continue
        toks = raw.strip().split("\t")
        if len(toks) >= 2 and re.search(r"[A-Za-z]", toks[-1]) and all(t.strip().isdigit() for t in toks[:-1]):
            names.append(toks[-1].strip())
            continue
        ev, names = None, []  # any other heading ends the relay block
    return out


def _open_bests(page) -> dict:
    best = {}
    for sec in page.used:
        for a in sec.athletes:
            vals = [v for v, flag in a.marks if flag == ""]
            if vals:
                best[(sec.event, A.normalise_name(a.name))] = min(vals)
    return best


def measure(raw_dir: Path) -> tuple[dict, int]:
    res: dict[tuple[str, str, str], list[float]] = {}
    teams = set()
    for f in sorted(raw_dir.glob("* Event Progress.txt")):
        text = f.read_text(errors="ignore")
        sex = "F" if f.name.lower().startswith("girls") else "M"
        pages = {p.year: p for p in A.parse_file(text, f.stem)}
        for year, body in _seasons(text):
            if year not in pages:
                continue
            best = _open_bests(pages[year])
            fastest: dict[str, tuple[float, float]] = {}
            for ev, names, t, races in relay_crews(body):
                legs = [best.get((LEG[ev], A.normalise_name(n))) for n in names]
                if None in legs:
                    continue
                teams.add(A.normalise_team(pages[year].team))
                gain = (sum(legs) - t) / 3
                res.setdefault((ev, sex, "all"), []).append(gain)
                if races >= 2:
                    res.setdefault((ev, sex, "2+"), []).append(gain)
                if ev not in fastest or t < fastest[ev][0]:
                    fastest[ev] = (t, gain)
            for ev, (_t, gain) in fastest.items():
                res.setdefault((ev, sex, "A"), []).append(gain)
    return res, len(teams)


def _cell(v: list[float] | None) -> str:
    if not v:
        return "–"
    v = sorted(v)
    q = lambda p: v[int(p * (len(v) - 1))]  # noqa: E731
    return f"{st.median(v):+.2f} ({q(.25):+.2f} to {q(.75):+.2f}, n {len(v)})"


def report(res: dict, n_teams: int) -> str:
    lines = [f"# Relay gain per leg (high school, {n_teams} teams)", "",
             "Seconds per leg 2-4 that the crew's season best beat the sum of its four runners' open season bests "
             "in the leg distance (negative = relay slower). Median (interquartile range, crews).", "",
             "| Relay | Sex | All crews | Crews with 2+ races | Fastest crew (A) |", "|---|---|---|---|---|"]
    for ev in LEG:
        for sex in ("M", "F"):
            lines.append(f"| {ev} | {'Boys' if sex == 'M' else 'Girls'} | " + " | ".join(
                _cell(res.get((ev, sex, k))) for k in ("all", "2+", "A")) + " |")
        both = [x for k in ("M", "F") for x in res.get((ev, k, "2+"), [])]
        lines.append(f"| {ev} | Both | {_cell([x for k in ('M', 'F') for x in res.get((ev, k, 'all'), [])])} | "
                     f"{_cell(both)} | {_cell([x for k in ('M', 'F') for x in res.get((ev, k, 'A'), [])])} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    text = report(*measure(args.raw))
    print(text)
    if args.out:
        args.out.write_text(text)


if __name__ == "__main__":
    main()
