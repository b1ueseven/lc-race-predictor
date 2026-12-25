"""Learn from the app's own teams, on top of the high school season pages.

The season pages can't be put on the server or in the repository, so what they teach is kept as sums
(models/params/hs_page_sums.json, written by racepred.validation.page_sums): for each fit and school, the
totals a least squares fit needs. Adding the app's races to those totals gives exactly the fit all the races
together would give. The file holds no athlete, no school name and no race.

What is learned:

* the high school correction, in season for every event and for season openers in the 800/1600 (hs_middle)
* next spring's 800/1600 season best (hs_next_season)
* how wide the first-race-of-the-season range is (season_opener)
* how much workouts count in the 100, 200 and 400. Its starting sizes are guesses and no season page has
  workouts, so this comes from the app's teams alone and waits for WORKOUT_RACES races.

**Accuracy check.** Every piece is fitted without a group of athletes (a whole team at a time once there are
three) and scored on their races, against the shipped weights. It must also hold up on each season-page school
with that school left out. A piece that is worse on either keeps its shipped weights.

**A race counts once.** A school in the season pages is recognized by its results (their short hashes are in
the sums file), and then only its races from later seasons are learned from. Two app teams with the same
results count as one.

**A deleted team's influence stays.** Before a team's rows are deleted, keep() adds what they teach to one set of
totals for every deleted team together, and learn() adds those totals back in. They hold no race, athlete or
team. A deleted team that joins again is recognized by its results, like a season-page school.
"""

from __future__ import annotations

import base64
import hashlib
import json
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from racepred.models import hs_middle, hs_next_season, season_opener
from racepred.validation import hs_next_season as next_fit
from racepred.validation import hs_seasons, season_openers

SUMS_FILE = Path(__file__).with_name("models") / "params" / "hs_page_sums.json"
VERSION = 1           # raise when the inputs or the method change, so older learned weights are dropped
MIN_ROWS = 30         # races before a piece is refitted at all
TOLERANCE = 0.005     # a refit may be this share worse before it is refused: less than that is noise
SAME_SCHOOL = 0.6     # share of results in common that makes two teams the same school
SAME_MIN = 20         # results needed to tell two app teams are the same school
SAME_EVENTS = ("400m", "800m", "1600m", "3200m")  # in the short sprints different schools share too many times
QUANTILE_POINTS = 101
KEPT_VERSION = 1      # raise only when a fit's inputs change: every deleted team's influence is then lost for good
KEPT_ATHLETES = 5     # totals from fewer athletes than this could give away a race, so they aren't kept
MISS_BIN = 0.001      # deleted teams' first-race misses are kept as counts, in steps of 0.1%
WORKOUT_EVENTS = ("100m", "200m", "400m")
WORKOUT_RACES = 150
WORKOUT_ATHLETES = 30
WORKOUT_PRIOR_SD = 0.5  # how far the true size may plausibly be from the guess (1 = the guess)


# ---- sums ------------------------------------------------------------------------

@dataclass
class Sums:
    A: np.ndarray
    b: np.ndarray
    yy: float
    n: int

    @classmethod
    def of(cls, X, y) -> Sums:
        return cls(X.T @ X, X.T @ y, float(y @ y), len(y))

    def __add__(self, o: Sums) -> Sums:
        return Sums(self.A + o.A, self.b + o.b, self.yy + o.yy, self.n + o.n)

    def __sub__(self, o: Sums) -> Sums:
        return Sums(self.A - o.A, self.b - o.b, self.yy - o.yy, self.n - o.n)

    def rss(self, w) -> float:
        return float(self.yy - 2 * w @ self.b + w @ self.A @ w)

    def pack(self) -> dict:
        return {"A": self.A[np.triu_indices(len(self.b))].tolist(), "b": self.b.tolist(), "yy": self.yy, "n": self.n}

    @classmethod
    def unpack(cls, d) -> Sums:
        k = len(d["b"])
        A = np.zeros((k, k))
        A[np.triu_indices(k)] = d["A"]
        return cls(A + np.triu(A, 1).T, np.array(d["b"]), d["yy"], d["n"])


@lru_cache(maxsize=1)
def page_sums() -> dict:
    return json.loads(SUMS_FILE.read_text())


def base_id() -> str:
    """Which season pages and method learned weights belong to."""
    return f"{VERSION}-{hashlib.sha256(SUMS_FILE.read_bytes()).hexdigest()[:12]}"


def result_codes(items) -> set[int]:
    """Short hashes of (sex, event, year, time), for telling whether two teams are the same school."""
    return {int.from_bytes(hashlib.sha256(f"{s}|{e}|{y}|{m:.2f}".encode()).digest()[:4], "big") for s, e, y, m in items}


def pack_codes(codes: set[int]) -> str:
    return base64.b64encode(zlib.compress(np.array(sorted(codes), dtype=">u4").tobytes(), 9)).decode()


def unpack_codes(text: str) -> set[int]:
    return set(np.frombuffer(zlib.decompress(base64.b64decode(text)), dtype=">u4").tolist())


def team_codes(hist, info, until: int | None = None) -> dict[str, set[int]]:
    out = defaultdict(list)
    for aid, marks in hist.items():
        team, sex = info[aid]
        out[team] += [(sex, m.event, m.date.year, m.mark) for m in marks
                      if m.venue != "xc" and m.event in SAME_EVENTS and (until is None or m.date.year <= until)]
    return {t: result_codes(x) for t, x in out.items()}


# ---- the least squares pieces ----------------------------------------------------

@dataclass
class Row:
    group: str     # what is left out together: a team or a set of athletes
    x: list[float]  # scaled as the fit wants them
    y: float
    base: float    # prediction = base + scale * (x . w)
    scale: float
    actual: float


def pieces(cases, spring) -> dict[tuple, list[tuple[str, str, Row]]]:
    """piece -> (team, athlete, row). A piece is one set of weights, named by where it goes in the weights files."""
    out = defaultdict(list)
    for c in cases:
        if c.sb is not None and c.app is not None:
            key, base, x = ("hs_middle", c.event, "in_season"), c.sb, hs_seasons._features(c)
        elif c.event in hs_middle.EVENTS and hs_seasons._is_opener(c):
            key, base, x = ("hs_middle", c.event, "opener"), hs_seasons.opener_base(c), hs_seasons._opener_features(c)
        else:
            continue
        out[key].append((c.team, c.athlete, Row("", [v / base for v in x], (c.actual - base) / base, base, base, c.actual)))
    for event in next_fit.DIST:
        for sex in ("M", "F"):
            for case, features in next_fit.FEATURES.items():
                for c in next_fit._subset(spring, event, sex, case):
                    out[("hs_next_season", event, sex, case)].append(
                        (c.team, c.athlete, Row("", features(c), c.sb, 0.0, 1.0, c.sb)))
    return out


def ridge_of(piece: tuple) -> float:
    return hs_seasons.RIDGE * 1e-4 if piece[0] == "hs_middle" else 0.0


def solve(s: Sums, ridge: float) -> np.ndarray:
    A = s.A + ridge * np.eye(len(s.b))
    d = np.sqrt(np.where(np.diag(A) > 0, np.diag(A), 1.0))  # same answer, but steadier with 1s next to 1000s
    return np.linalg.lstsq(A / np.outer(d, d), s.b / d, rcond=1e-14)[0] / d


def _xy(rows: list[Row]):
    return np.array([r.x for r in rows]), np.array([r.y for r in rows])


def _miss(rows: list[Row], w) -> float:
    """Average miss as a percent of the time."""
    X, _ = _xy(rows)
    pred = np.array([r.base for r in rows]) + np.array([r.scale for r in rows]) * (X @ w)
    actual = np.array([r.actual for r in rows])
    return float(np.mean(np.abs(pred - actual) / actual) * 100)


def _checked(before: float, after: float, races: int, kept: dict | None) -> tuple[int, float, float]:
    """(races, average before, average after) with the deleted teams' share. before and after are totals."""
    k = kept or {"races": 0, "before": 0.0, "after": 0.0}
    n = races + k["races"]
    return n, (before + k["before"]) / n, (after + k["after"]) / n


def fit_piece(piece: tuple, stored: dict, rows: list[Row], kept: dict | None = None) -> tuple[np.ndarray, dict, Sums]:
    """(weights with the app's races added, how the check went, the sums of the races in rows)

    kept: what deleted teams left behind for this piece (see keep)."""
    ridge, schools = ridge_of(piece), [Sums.unpack(s) for s in stored["schools"]]
    pages = sum(schools[1:], schools[0])
    shipped = solve(pages, ridge)
    size = len(pages.b)
    gone = Sums.unpack(kept["sums"]) if kept else Sums(np.zeros((size, size)), np.zeros(size), 0.0, 0)
    before = after = 0.0
    live = Sums(np.zeros((size, size)), np.zeros(size), 0.0, 0)
    if rows:
        X, y = _xy(rows)
        # The season pages were fitted without their worst 2% (jogged races, typos); the same line is used here.
        ok = np.abs(X @ shipped - y) <= stored["cut"]
        groups = np.array([r.group for r in rows])
        for g in sorted(set(groups)):
            test, train = [r for r, m in zip(rows, groups == g) if m], ok & (groups != g)
            w = solve(pages + gone + Sums.of(X[train], y[train]), ridge)
            before += len(test) * _miss(test, shipped)
            after += len(test) * _miss(test, w)
        live = Sums.of(X[ok], y[ok])
    app = gone + live
    old = sum(s.rss(solve(pages - s, ridge)) for s in schools)
    new = sum(s.rss(solve(pages - s + app, ridge)) for s in schools)
    n, a, b = _checked(before, after, len(rows), kept)
    drift = (max(new, 0) / old) ** 0.5
    return solve(pages + app, ridge), {
        "races": n, "before": round(a, 4), "after": round(b, 4), "pages": round(drift, 5),
        "used": bool(b <= a * (1 + TOLERANCE) and drift <= 1 + TOLERANCE)}, live


# ---- first-race range ------------------------------------------------------------

def opener_misses(cases) -> dict[tuple, list[tuple[str, str, float]]]:
    """(event, sex) -> (team, athlete, miss on the range's scale). Uses the shipped shift, which stays."""
    w = season_opener.load_weights()
    out = defaultdict(list)
    for r in season_openers.build(cases):
        fit = w.get(r.event)
        if fit and r.sex in fit["typical"]:
            shift = float(np.dot(season_opener.features(r.sex, r.n_races), fit["shift"])) if fit["shift"] else 0.0
            out[(r.event, r.sex)].append(
                (r.team, r.athlete, (r.miss - shift) / season_opener.speed_scale(r.pred, fit["typical"][r.sex])))
    return out


def _range(points, n_pages: int, extra) -> list[float]:
    """10th and 90th percentile of the season pages' misses (as evenly weighted points) and the app's."""
    v = np.concatenate([points, extra])
    weight = np.concatenate([np.full(len(points), n_pages / len(points)), np.ones(len(extra))])
    order = np.argsort(v)
    at = (np.cumsum(weight[order]) - weight[order] / 2) / weight.sum()
    return [float(np.interp(q, at, v[order])) for q in season_openers.QUANTILES]


def _pinball(misses, lo_hi) -> float:
    """Loss that is lowest when the range holds the 10th to 90th percentile."""
    m = np.asarray(misses)
    return float(np.mean([np.maximum(q * (m - e), (q - 1) * (m - e)) for q, e in zip(season_openers.QUANTILES, lo_hi)]))


def fit_range(stored: dict, shipped: list[float], rows: list[tuple[str, float]],
              kept: dict | None = None) -> tuple[list[float], dict]:
    points = np.array(stored["points"])
    gone = np.array([int(b) * MISS_BIN for b, n in kept["bins"].items() for _ in range(n)] if kept else [])
    groups, misses = np.array([g for g, _ in rows]), np.array([m for _, m in rows])
    before = after = 0.0
    for g in sorted(set(groups)):
        test = misses[groups == g]
        before += len(test) * _pinball(test, shipped)
        after += len(test) * _pinball(test, _range(points, stored["n"], np.concatenate([gone, misses[groups != g]])))
    got = _range(points, stored["n"], np.concatenate([gone, misses]))
    drift = _pinball(points, got) / _pinball(points, shipped)
    n, a, b = _checked(before, after, len(rows), kept)
    return got, {"races": n, "before": round(a, 6), "after": round(b, 6), "pages": round(drift, 5),
                 "used": bool(b <= a * (1 + TOLERANCE) and drift <= 1 + TOLERANCE)}


# ---- workouts --------------------------------------------------------------------

def workout_rows(hist, info, workouts, predict, counted=None) -> dict[str, list[tuple[str, float, float]]]:
    """event -> (athlete, how far workouts moved the prediction, result minus the prediction without them).

    Both as a share of the result, for every race whose prediction they moved. predict(marks, workouts, sex, day)
    gives {event: prediction} from the general models with workouts at their guessed size. counted: team -> last
    season already in the deleted teams' totals.
    """
    out = defaultdict(list)
    for aid, sets in workouts.items():
        team, sex = info[aid]
        marks = hist.get(aid, [])
        done = (counted or {}).get(team, 0)
        days = sorted({m.date for m in marks if m.event in WORKOUT_EVENTS and m.venue != "xc" and not m.hand_timed})
        for day in days:
            recent = [w for w in sets if 0 < (day - w.date).days <= 42]
            prior = [m for m in marks if m.date < day]
            if not recent or not prior or day.year <= done:
                continue
            with_, without = predict(prior, recent, sex, day), predict(prior, [], sex, day)
            for m in marks:
                e = m.event
                if (m.date == day and e in WORKOUT_EVENTS and m.venue != "xc" and not m.hand_timed
                        and e in with_ and e in without and with_[e] != without[e]):
                    out[e].append((aid, (with_[e] - without[e]) / m.mark, (m.mark - without[e]) / m.mark))
    return out


def workout_sums(rows) -> dict[str, Sums]:
    """fold of athletes -> sums of result = a + b * moved."""
    out = defaultdict(list)
    for athlete, d, r in rows:
        out[_fold(athlete)].append((d, r))
    return {f: Sums.of(np.array([[1.0, d] for d, _ in v]), np.array([r for _, r in v])) for f, v in out.items()}


def _workout_size(s: Sums) -> float:
    """How many times its guessed size the workouts' effect should be, pulled toward 1 when the data is thin."""
    dd = s.A[1, 1] - s.A[0, 1] ** 2 / s.n
    dr = s.b[1] - s.A[0, 1] * s.b[0] / s.n
    rr = s.yy - s.b[0] ** 2 / s.n
    pull = max(rr - 2 * dr + dd, 0.0) / s.n / WORKOUT_PRIOR_SD ** 2
    total = dd + pull
    return float(min(max(1 + (dr - dd) / total, 0.0), 2.0)) if total > 0 else 1.0


def fit_workouts(rows, kept: dict | None = None) -> tuple[float, dict]:
    folds = workout_sums(rows)
    for f, s in (kept["folds"] if kept else {}).items():
        folds[f] = folds[f] + Sums.unpack(s) if f in folds else Sums.unpack(s)
    n = sum(s.n for s in folds.values())
    athletes = len({a for a, _, _ in rows}) + (kept["athletes"] if kept else 0)
    info = {"races": n, "athletes": athletes, "needed": WORKOUT_RACES, "used": False}
    if n < WORKOUT_RACES or athletes < WORKOUT_ATHLETES or len(folds) < 2:
        return 1.0, info
    every = list(folds.values())
    total = sum(every[1:], every[0])
    typical = lambda squares: (max(squares, 0.0) / n) ** 0.5  # root mean square miss
    before = typical(total.rss(np.array([0.0, 1.0])))
    after = typical(sum(s.rss(np.array([0.0, _workout_size(total - s)])) for s in every))
    got = round(_workout_size(total), 3)
    return got, {**info, "before": round(100 * before, 4), "after": round(100 * after, 4), "size": got,
                 "used": after < before}


# ---- all of it -------------------------------------------------------------------

def _fold(athlete) -> str:
    return "abcde"[hashlib.sha256(str(athlete).encode()).digest()[0] % 5]


@dataclass
class Learned:
    weights: dict = field(default_factory=dict)  # model -> whole weights dict, only where something passed
    report: dict = field(default_factory=dict)


def _drop_copies(hist, info):
    """Leave out an app team whose results are another, larger app team's."""
    codes = team_codes(hist, info)
    keep = []
    for t in sorted(codes, key=lambda t: (-len(codes[t]), t)):
        if len(codes[t]) < SAME_MIN or all(len(codes[t] & codes[k]) < SAME_SCHOOL * len(codes[t]) for k in keep):
            keep.append(t)
    return {a: m for a, m in hist.items() if info[a][0] in keep}


def _counted(hist, info, sums, kept) -> tuple[dict[str, int], dict[str, int]]:
    """Two of team -> last season already counted: as a season-page school, and as a team that was deleted."""
    pages = [unpack_codes(s) for s in sums["codes"]]
    in_pages = {t: sums["last_season"] for t, c in team_codes(hist, info, sums["last_season"]).items()
                if c and max(len(c & s) for s in pages) >= SAME_SCHOOL * len(c)}
    in_kept: dict[str, int] = {}
    for school in kept.get("schools", []):
        known = unpack_codes(school["codes"])
        for t, c in team_codes(hist, info, school["until"]).items():
            c = _short(c)
            if len(c) >= SAME_MIN and len(c & known) >= SAME_SCHOOL * len(c):
                in_kept[t] = max(in_kept.get(t, 0), school["until"])
    return in_pages, in_kept


def _short(codes: set[int]) -> set[int]:
    """Codes cut to 16 bits. Many results share each one, so they can't be turned back into times."""
    return {c & 0xFFFF for c in codes}


def _build(hist, info, sums, kept):
    """(races, spring season bests, deleted-team seasons) with what is already counted left out."""
    in_pages, in_kept = _counted(hist, info, sums, kept)
    new = lambda c: c.season > max(in_pages.get(c.team, 0), in_kept.get(c.team, 0))
    return ([c for c in hs_seasons.build_cases(hist, info) if new(c)],
            [c for c in next_fit.build_cases(hist, info) if new(c)], in_kept)


def _correct_openers(cases, weights: dict) -> None:
    """The first-race range is measured around the corrected 800/1600."""
    for c in cases:
        if c.event in hs_middle.EVENTS and hs_seasons._is_opener(c):
            c.opener = hs_seasons.predict_opener(np.array(weights[c.event]["opener"]), c)


def learn(hist: dict, info: dict, workouts: dict, predict, kept: dict | None = None) -> Learned:
    """hist: athlete -> races by date (as hs_seasons.load), info: athlete -> (team, sex),
    workouts: athlete -> logged sets. See workout_rows for predict, and keep for kept."""
    sums, kept = page_sums(), kept or {}
    hist = _drop_copies(hist, info)
    cases, spring, in_kept = _build(hist, info, sums, kept)
    teams = {c.team for c in cases}
    group = (lambda team, athlete: team) if len(teams) >= 3 else (lambda team, athlete: _fold(athlete))

    out = Learned(report={"races": len(cases) + kept.get("races", 0), "teams": len(teams), "pieces": {}, "workouts": {}})
    shipped = {"hs_middle": hs_middle.load_weights(), "hs_next_season": hs_next_season.load_weights(),
               "season_opener": season_opener.load_weights()}

    def place(path: tuple, value):
        """Put learned weights at their place in a copy of the shipped file."""
        spot = out.weights.setdefault(path[0], json.loads(json.dumps(shipped[path[0]])))
        for k in path[1:-1]:
            spot = spot[k]
        spot[path[-1]] = value

    found = pieces(cases, spring)
    for name, stored in sums["pieces"].items():
        piece, gone = tuple(name.split("/")), kept.get("pieces", {}).get(name)
        rows = [Row(group(t, a), r.x, r.y, r.base, r.scale, r.actual) for t, a, r in found.get(piece, [])]
        if len(rows) + (gone["races"] if gone else 0) < MIN_ROWS:
            continue
        w, check, _ = fit_piece(piece, stored, rows, gone)
        out.report["pieces"][name] = check
        if check["used"]:
            path = piece if piece[0] == "hs_middle" else (*piece, "w")
            place(path, [round(float(v), 6) for v in w])

    _correct_openers(cases, out.weights.get("hs_middle") or shipped["hs_middle"])
    missed = opener_misses(cases)
    for name, stored in sums["openers"].items():
        (event, sex), gone = name.split("/"), kept.get("openers", {}).get(name)
        rows = [(group(t, a), m) for t, a, m in missed.get((event, sex), [])]
        if len(rows) + (gone["races"] if gone else 0) < MIN_ROWS:
            continue
        got, check = fit_range(stored, shipped["season_opener"][event]["range"][sex], rows, gone)
        out.report["pieces"][f"season_opener/{name}"] = check
        if check["used"]:
            place(("season_opener", event, "range", sex), [round(v, 5) for v in got])

    moved = workout_rows(hist, info, {a: w for a, w in workouts.items() if a in hist}, predict, in_kept)
    for event in WORKOUT_EVENTS:
        size, check = fit_workouts(moved.get(event, []), kept.get("workouts", {}).get(event))
        out.report["workouts"][event] = check
        if check["used"]:
            out.weights.setdefault("workouts", {})[event] = size
    return out


# ---- deleted teams ---------------------------------------------------------------

def keep(kept: dict | None, team: str, hist: dict, info: dict, workouts: dict, predict, weights: dict | None = None) -> dict:
    """kept with this team's influence added, for learn() to use once the team's rows are deleted.

    hist, info and workouts are every team's, so a team that is a copy of another isn't added. weights: the learned
    weights in use. The result is plain numbers for JSON: sums, counts, how the accuracy check went, and short codes
    for recognizing the school if it joins again.
    """
    before, kept = kept or {}, json.loads(json.dumps(kept or {}))
    for k in ("pieces", "openers", "workouts"):
        kept.setdefault(k, {})
    sums = page_sums()
    hist = {a: m for a, m in _drop_copies(hist, info).items() if info[a][0] == team}
    if not hist:
        return before
    cases, spring, in_kept = _build(hist, info, sums, kept)
    added = []

    def add(kind: str, name: str, athletes, new: dict, merge):
        """Add to what is there, unless it would still be from only a few athletes."""
        old = kept[kind].get(name)
        new["athletes"] = len(set(athletes)) + (old["athletes"] if old else 0)
        if new["athletes"] >= KEPT_ATHLETES:
            kept[kind][name] = merge(old, new) if old else new
            added.append(name)

    def checked(check: dict) -> dict:  # fit_piece and fit_range already count the old share in
        return {"races": check["races"], "before": check["before"] * check["races"], "after": check["after"] * check["races"]}

    for piece, found in pieces(cases, spring).items():
        name = "/".join(piece)
        if name in sums["pieces"]:
            rows = [Row(_fold(a), r.x, r.y, r.base, r.scale, r.actual) for _, a, r in found]
            _, check, mine = fit_piece(piece, sums["pieces"][name], rows, kept["pieces"].get(name))
            add("pieces", name, (a for _, a, _ in found), {**checked(check), "sums": mine.pack()},
                lambda old, new: {**new, "sums": (Sums.unpack(old["sums"]) + Sums.unpack(new["sums"])).pack()})

    _correct_openers(cases, (weights or {}).get("hs_middle") or hs_middle.load_weights())
    for (event, sex), found in opener_misses(cases).items():
        name = f"{event}/{sex}"
        if name in sums["openers"]:
            _, check = fit_range(sums["openers"][name], season_opener.load_weights()[event]["range"][sex],
                                 [(_fold(a), m) for _, a, m in found], kept["openers"].get(name))
            bins = Counter(str(round(m / MISS_BIN)) for _, _, m in found)
            add("openers", name, (a for _, a, _ in found), {**checked(check), "bins": dict(bins)},
                lambda old, new: {**new, "bins": dict(Counter(old["bins"]) + Counter(new["bins"]))})

    moved = workout_rows(hist, info, {a: w for a, w in workouts.items() if a in hist}, predict, in_kept)
    for event, rows in moved.items():
        def merge(old, new):
            folds = dict(old["folds"])
            for f, s in new["folds"].items():
                folds[f] = (Sums.unpack(folds[f]) + Sums.unpack(s)).pack() if f in folds else s
            return {**new, "folds": folds}
        add("workouts", event, (a for a, _, _ in rows),
            {"folds": {f: s.pack() for f, s in workout_sums(rows).items()}}, merge)

    if not added:
        return before
    kept["races"] = kept.get("races", 0) + len(cases)
    until = max(m.date.year for marks in hist.values() for m in marks)
    codes = _short(team_codes(hist, info).get(team, set()))
    if len(codes) >= SAME_MIN:
        kept.setdefault("schools", []).append({"until": until, "codes": pack_codes(codes)})
    return kept
