"""800m and 1600m models fitted to race data.

Same approach as the fitted 400 (models/fitted_400.py), adapted for
middle distance:

* Events are grouped into families and every mark is converted to the
  family's standard distance: 1500m, 1600m and the mile all count as a
  "1600"; 3000m, 3200m, 2 mile and 5000m all count as a "3200". The
  conversion is the usual power law, time x (distance ratio) ** 1.07
  (DISTANCE_EXPONENT, checked on NRCD in reports/model_middle_v1.md).
* The model works in log time, so a conversion is a ratio (a 2% gap is
  2% for a 2:00 runner and for a 2:40 runner).
* Best cross country time of the past year (5K, 6K or 8K, converted)
  is an optional input. It cut the 1600 error by about 2% on held-out
  athletes; courses vary, so it never replaces a track mark.
* For the target event it uses the athlete's best in the past year, the
  most recent race, a date-weighted "form" mark and the days since the
  last race. Other events (400, 800 or 1600, 3200) come in as bests.
* Each combination of available marks gets its own fit, per sex. Rare
  combinations drop the least useful mark until there is enough data
  (then men and women are pooled, as a last resort).
* The likely range is the 10th-90th percentile of past errors in seconds
  for that sex, input type and speed tier: about 8 in 10 races land inside.

Inputs are race marks only. Workout inputs for middle distance are not in
yet, on purpose: they will be added from the coach's own sessions once
those are logged alongside races, and they will refine a prediction,
never be required.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

PARAMS_DIR = Path(__file__).resolve().parent / "params"

DISTANCE_EXPONENT = 1.07
DISTANCES = {"400m": 400.0, "600m": 600.0, "800m": 800.0, "1000m": 1000.0,
             "1500m": 1500.0, "1600m": 1600.0, "mile": 1609.344,
             "3000m": 3000.0, "3200m": 3200.0, "2mile": 3218.688, "5000m": 5000.0,
             "xc:5000m": 5000.0, "xc:6000m": 6000.0, "xc:8000m": 8000.0}
# Family -> member event codes. Marks are converted to the family's distance.
FAMILIES = {
    "400": ("400m",),
    "800": ("800m",),
    "1600": ("1500m", "1600m", "mile"),
    "3200": ("3000m", "3200m", "2mile", "5000m"),
    # Cross country, converted to a 3200-equivalent but kept apart from track
    # marks: courses differ, so it gets its own fitted weight.
    "xc": ("xc:5000m", "xc:6000m", "xc:8000m"),
}
FAMILY_DISTANCE = {"400": 400.0, "800": 800.0, "1600": 1600.0, "3200": 3200.0, "xc": 3200.0}
FAMILY_OF = {code: fam for fam, codes in FAMILIES.items() for code in codes}
# Plausible family-equivalent times (seconds); marks outside are typos or jogs.
SANE = {"400": (43.0, 110.0), "800": (100.0, 240.0), "1600": (220.0, 600.0),
        "3200": (480.0, 1300.0), "xc": (480.0, 1300.0)}

TARGETS = ("800", "1600")
# Other families used as inputs for each target, in the order they are
# dropped when a combination is too rare to fit.
OTHER_INPUTS = {"800": ("xc", "400", "3200", "1600"), "1600": ("xc", "400", "3200", "800")}

# Event codes that get their own fitted offset on top of the distance
# conversion. Empty on purpose: on NRCD, 1600m races run 4-7 s slower than
# athletes' 1500/mile form, and an offset fixed that there, but it is a
# college club meet effect. On high school 1600s it made predictions 4 s too
# slow (7.0 s average error vs 5.7 s without), and NRCD error overall was
# the same either way (8.44 vs 8.46 s).
CODE_OFFSETS: dict[str, tuple[str, ...]] = {}

MIN_ROWS = 40
RIDGE = 1e-3
TRIM_LOG = 0.10  # races more than ~10% from a first fit are left out of the second fit
INTERVAL = (0.10, 0.90)
LOOKBACK_DAYS = 365
# Speed tiers (predicted seconds) for ranges: slower athletes vary more.
TIERS = {
    "800": {"M": (120.0, 135.0), "F": (140.0, 160.0)},
    "1600": {"M": (270.0, 310.0), "F": (320.0, 370.0)},
}
DEFAULT_RANGE = {"800": (-4.0, 4.0), "1600": (-10.0, 10.0)}


def to_family(event_code: str, mark: float, family: str | None = None) -> tuple[str, float]:
    """Convert a mark to its family's standard distance (or to `family`'s)."""
    fam = family or FAMILY_OF[event_code]
    ratio = FAMILY_DISTANCE[fam] / DISTANCES[event_code]
    return fam, mark * ratio ** DISTANCE_EXPONENT


def from_family(family: str, mark: float, event_code: str) -> float:
    """Convert a family-equivalent time to a specific event, e.g. a 1600 to a 1500."""
    ratio = DISTANCES[event_code] / FAMILY_DISTANCE[family]
    return mark * ratio ** DISTANCE_EXPONENT


@dataclass
class Marks:
    """What is known about an athlete before a race. Times in seconds,
    already converted to family equivalents."""

    sex: str | None
    # Past races in the target family: (days before the race, mark, venue), newest first.
    prior: list[tuple[int, float, str]] = field(default_factory=list)
    # Best marks in other families in the past year, e.g. {"400": 58.2, "3200": 640.0}.
    others: dict[str, float] = field(default_factory=dict)
    target_indoor: bool = False
    # Event codes of the race being predicted and of the most recent race in
    # the family (e.g. "1500m", "mile"). Only used for distances listed in
    # CODE_OFFSETS (none at present, see there).
    target_code: str | None = None
    recent_code: str | None = None


def form(prior, half_life: float) -> float:
    """Date-weighted mean of past races (in log time). half_life in days."""
    w = [1.0 if math.isinf(half_life) else 0.5 ** (d / half_life) for d, _, _ in prior]
    return math.exp(sum(wi * math.log(m) for wi, (_, m, _) in zip(w, prior)) / sum(w))


def available(m: Marks, target: str) -> frozenset[str]:
    keys = {f"has_{target}"} if m.prior else set()
    keys |= {k for k in OTHER_INPUTS[target] if m.others.get(k) is not None}
    return frozenset(keys)


def features(m: Marks, target: str, pattern, half_life: float, pooled: bool) -> list[float]:
    row = [1.0, 1.0 if m.target_indoor else 0.0]
    row += [1.0 if m.target_code == c else 0.0 for c in CODE_OFFSETS.get(target, ())]
    if pooled:
        row.append(1.0 if m.sex == "F" else 0.0)
    if f"has_{target}" in pattern:
        row += [
            math.log(form(m.prior, half_life)),
            math.log(min(x for _, x, _ in m.prior)),
            math.log(m.prior[0][1]),
            math.log1p(m.prior[0][0]),
            1.0 if m.prior[0][2] == "indoor" else 0.0,
        ]
        row += [1.0 if m.recent_code == c else 0.0 for c in CODE_OFFSETS.get(target, ())]
    for k in OTHER_INPUTS[target]:
        if k in pattern:
            row.append(math.log(m.others[k]))
    return row


def _key(sex, pattern) -> str:
    return f"{sex}|{','.join(sorted(pattern)) or 'none'}"


def _fallbacks(pattern, target):
    current = set(pattern)
    yield frozenset(current)
    for k in OTHER_INPUTS[target]:
        if k in current and len(current) > 1:
            current.discard(k)
            yield frozenset(current)


class FittedMiddle:
    def __init__(self, target: str, half_life: float = 60.0):
        if target not in TARGETS:
            raise ValueError(f"target must be one of {TARGETS}")
        self.target = target
        self.half_life = half_life
        self.coefs: dict[str, list[float]] = {}
        self.counts: dict[str, int] = {}
        self.intervals: dict[str, tuple[float, float]] = {}

    def _interval_keys(self, m: Marks, prediction: float, used: str) -> list[str]:
        group = "has" if m.prior else "none"
        # Without a mark in the event, how wide the range is depends on which
        # events are known (a 400 alone says much less than an 800), so the
        # range for that exact combination comes first.
        keys = [f"model:{used}"] if not m.prior else []
        if m.sex in TIERS[self.target]:
            fast, mid = TIERS[self.target][m.sex]
            tier = "fast" if prediction < fast else "mid" if prediction < mid else "slow"
            keys.append(f"{m.sex}|{group}|{tier}")
        keys += [f"{m.sex}|{group}", f"*|{group}"]
        return keys

    # ---- fitting -------------------------------------------------------
    def fit(self, data: list[tuple[Marks, float]]) -> "FittedMiddle":
        self._fit_coefs(data)
        kept = [(m, a) for m, a in data
                if (p := self._point(m)) is None or abs(math.log(a / p[0])) <= TRIM_LOG]
        self._fit_coefs(kept)
        self._fit_intervals(data)
        return self

    def _fit_coefs(self, data) -> None:
        self.coefs, self.counts = {}, {}
        by_key: dict[str, list] = {}
        for m, actual in data:
            pattern = available(m, self.target)
            if not pattern:
                continue
            for sex in (m.sex, "*"):
                for p in _fallbacks(pattern, self.target):
                    by_key.setdefault(_key(sex, p), []).append((m, actual))
        for key, rows in by_key.items():
            if len(rows) < MIN_ROWS:
                continue
            sex, pat = key.split("|")
            pattern = frozenset() if pat == "none" else frozenset(pat.split(","))
            X = np.array([features(m, self.target, pattern, self.half_life, sex == "*")
                          for m, _ in rows])
            y = np.log([a for _, a in rows])
            penalty = RIDGE * len(rows) * np.eye(X.shape[1])
            penalty[0, 0] = 0.0
            # Columns that never vary (e.g. no indoor races) get the penalty only.
            coef = np.linalg.solve(X.T @ X + penalty, X.T @ y)
            self.coefs[key] = coef.tolist()
            self.counts[key] = len(rows)

    def _fit_intervals(self, data) -> None:
        self.intervals = {}
        residuals: dict[str, list[float]] = {}
        for m, actual in data:
            p = self._point(m)
            if p is None:
                continue
            for key in self._interval_keys(m, p[0], p[1]):
                residuals.setdefault(key, []).append(actual - p[0])
        for key, res in residuals.items():
            if len(res) >= MIN_ROWS:
                lo, hi = np.quantile(res, INTERVAL)
                self.intervals[key] = (float(lo), float(hi))

    # ---- prediction ----------------------------------------------------
    def _point(self, m: Marks):
        pattern = available(m, self.target)
        if not pattern:
            return None
        for sex in (m.sex, "*"):
            for p in _fallbacks(pattern, self.target):
                key = _key(sex, p)
                if key in self.coefs:
                    x = features(m, self.target, p, self.half_life, sex == "*")
                    return float(math.exp(np.dot(self.coefs[key], x))), key
        return None

    def predict(self, m: Marks) -> dict | None:
        point = self._point(m)
        if point is None:
            return None
        pred, used = point
        lo, hi = next((self.intervals[k] for k in self._interval_keys(m, pred, used)
                       if k in self.intervals), DEFAULT_RANGE[self.target])
        return {"prediction": pred, "range_low": pred + lo, "range_high": pred + hi,
                "model": used}

    # ---- persistence ---------------------------------------------------
    def to_dict(self) -> dict:
        return {"target": self.target,
                "half_life_days": None if math.isinf(self.half_life) else self.half_life,
                "distance_exponent": DISTANCE_EXPONENT,
                "coefs": self.coefs, "counts": self.counts, "intervals": self.intervals}

    @classmethod
    def from_dict(cls, d: dict) -> "FittedMiddle":
        hl = math.inf if d["half_life_days"] is None else d["half_life_days"]
        model = cls(d["target"], hl)
        model.coefs = d["coefs"]
        model.counts = d["counts"]
        model.intervals = {k: tuple(v) for k, v in d["intervals"].items()}
        return model

    def save(self, path: Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=1, sort_keys=True))

    @classmethod
    def load(cls, path: Path) -> "FittedMiddle":
        return cls.from_dict(json.loads(Path(path).read_text()))


def load_default(target: str) -> FittedMiddle:
    return FittedMiddle.load(PARAMS_DIR / f"fitted_{target}_v1.json")
