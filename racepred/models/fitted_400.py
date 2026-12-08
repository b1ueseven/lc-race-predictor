"""A 400m model fitted to race data.

What it changes compared with the baseline:

* Conversions and weights are fitted by least squares, separately for men
  and women, instead of being hand-set.
* Recent 400s count more: past 400s are combined into a "form" mark with
  exponential date weighting (the half-life is chosen by cross-validation),
  alongside the PR and the last race.
* An 800 PR is used when there is one.
* Each combination of available marks gets its own fit. If a combination
  is too rare to fit, the least useful mark is dropped until there is
  enough data (then men and women are pooled, as a last resort).
* The likely range is the 10th-90th percentile of past errors for that
  sex and input type, so it should contain about 80% of races.

Every input except a 400, 200, 100 or 800 mark is optional and unused
today. Workout marks, relay splits and coach adjustments will refine the
prediction when entered, never be required.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# Inputs in the order they are dropped when a combination is too rare.
DROP_ORDER = ("pr_100", "pr_800", "pr_200", "has_400")
MIN_ROWS = 40
RIDGE = 1e-3  # tiny, only to keep near-collinear fits stable
# Races more than this far from a first fit are left out of the second fit.
# Public results include jogged heats, injuries and typos; trimming them
# improved cross-validated error by about 2.5%. The range is still measured
# on every race, so it stays honest.
TRIM_SECONDS = 4.0
INTERVAL = (0.10, 0.90)
# Slower athletes vary more race to race, so ranges are measured separately
# for each speed tier (by predicted time, in seconds).
TIERS = {"M": (52.0, 57.0), "F": (62.0, 68.0)}
LOOKBACK_DAYS = 365


@dataclass
class Marks:
    """What is known about an athlete before a race. Times in seconds."""

    sex: str | None
    prior_400s: list[tuple[int, float, str]]  # (days before race, mark, venue)
    pr_200: float | None = None
    pr_100: float | None = None
    pr_800: float | None = None
    target_indoor: bool = False

    @classmethod
    def from_case(cls, case) -> "Marks":
        return cls(case.sex, case.prior_400s, case.pr_200, case.pr_100, case.pr_800,
                   case.venue == "indoor")


def form_400(prior_400s, half_life: float) -> float:
    """Date-weighted mean of past 400s. half_life in days; inf = plain mean."""
    weights = [1.0 if math.isinf(half_life) else 0.5 ** (d / half_life) for d, _, _ in prior_400s]
    return sum(w * m for w, (_, m, _) in zip(weights, prior_400s)) / sum(weights)


def available(m: Marks) -> frozenset[str]:
    keys = set()
    if m.prior_400s:
        keys.add("has_400")
    for k in ("pr_200", "pr_100", "pr_800"):
        if getattr(m, k) is not None:
            keys.add(k)
    return frozenset(keys)


def features(m: Marks, pattern: frozenset[str], half_life: float, pooled: bool) -> list[float]:
    row = [1.0, 1.0 if m.target_indoor else 0.0]
    if pooled:
        row.append(1.0 if m.sex == "F" else 0.0)
    if "has_400" in pattern:
        row += [
            form_400(m.prior_400s, half_life),
            min(x for _, x, _ in m.prior_400s),
            m.prior_400s[0][1],  # most recent
            math.log1p(m.prior_400s[0][0]),  # days since last 400
        ]
    for k in ("pr_200", "pr_100", "pr_800"):
        if k in pattern:
            row.append(getattr(m, k))
    return row


def _key(sex: str, pattern: frozenset[str]) -> str:
    return f"{sex}|{','.join(sorted(pattern)) or 'none'}"


def _fallbacks(pattern: frozenset[str]):
    """The pattern, then smaller patterns dropping the least useful marks first."""
    current = set(pattern)
    yield frozenset(current)
    for k in DROP_ORDER:
        if k in current and len(current) > 1:
            current.discard(k)
            yield frozenset(current)


def _interval_keys(m: Marks, prediction: float) -> list[str]:
    """Interval groups from most to least specific."""
    group = "has_400" if m.prior_400s else "no_400"
    keys = []
    if m.sex in TIERS:
        fast, mid = TIERS[m.sex]
        tier = "fast" if prediction < fast else "mid" if prediction < mid else "slow"
        keys.append(f"{m.sex}|{group}|{tier}")
    keys += [f"{m.sex}|{group}", f"*|{group}"]
    return keys


class Fitted400:
    def __init__(self, half_life: float = 60.0):
        self.half_life = half_life
        self.coefs: dict[str, list[float]] = {}
        self.counts: dict[str, int] = {}
        self.intervals: dict[str, tuple[float, float]] = {}

    # ---- fitting -------------------------------------------------------
    def fit(self, data: list[tuple[Marks, float]]) -> "Fitted400":
        self._fit_coefs(data)
        kept = [(m, a) for m, a in data
                if (p := self._point(m)) is None or abs(a - p[0]) <= TRIM_SECONDS]
        self._fit_coefs(kept)
        self._fit_intervals(data)
        return self

    def _fit_coefs(self, data: list[tuple[Marks, float]]) -> None:
        self.coefs, self.counts = {}, {}
        by_key: dict[str, list[tuple[Marks, float]]] = {}
        for m, actual in data:
            pattern = available(m)
            if not pattern:
                continue
            for sex in (m.sex, "*"):
                for p in _fallbacks(pattern):
                    by_key.setdefault(_key(sex, p), []).append((m, actual))

        for key, rows in by_key.items():
            if len(rows) < MIN_ROWS:
                continue
            sex, pat = key.split("|")
            pattern = frozenset() if pat == "none" else frozenset(pat.split(","))
            pooled = sex == "*"
            X = np.array([features(m, pattern, self.half_life, pooled) for m, _ in rows])
            y = np.array([a for _, a in rows])
            penalty = RIDGE * len(rows) * np.eye(X.shape[1])
            penalty[0, 0] = 0.0
            coef = np.linalg.solve(X.T @ X + penalty, X.T @ y)
            self.coefs[key] = coef.tolist()
            self.counts[key] = len(rows)

    def _fit_intervals(self, data: list[tuple[Marks, float]]) -> None:
        self.intervals = {}
        # Interval: residual quantiles per sex and whether a 400 was available.
        residuals: dict[str, list[float]] = {}
        for m, actual in data:
            pred = self._point(m)
            if pred is None:
                continue
            for key in _interval_keys(m, pred[0]):
                residuals.setdefault(key, []).append(actual - pred[0])
        for key, res in residuals.items():
            if len(res) >= MIN_ROWS:
                lo, hi = np.quantile(res, INTERVAL)
                self.intervals[key] = (float(lo), float(hi))

    # ---- prediction ----------------------------------------------------
    def _point(self, m: Marks) -> tuple[float, str] | None:
        pattern = available(m)
        if not pattern:
            return None
        for sex in (m.sex, "*"):
            for p in _fallbacks(pattern):
                key = _key(sex, p)
                if key in self.coefs:
                    x = features(m, p, self.half_life, sex == "*")
                    return float(np.dot(self.coefs[key], x)), key
        return None

    def predict(self, m: Marks) -> dict | None:
        """Prediction and 80% range, or None if no fitted combination applies
        (callers fall back to the baseline then)."""
        point = self._point(m)
        if point is None:
            return None
        pred, used = point
        lo, hi = next(
            (self.intervals[k] for k in _interval_keys(m, pred) if k in self.intervals),
            (-1.5, 1.5),
        )
        return {"prediction": pred, "range_low": pred + lo, "range_high": pred + hi, "model": used}

    # ---- persistence ---------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "half_life_days": None if math.isinf(self.half_life) else self.half_life,
            "coefs": self.coefs,
            "counts": self.counts,
            "intervals": self.intervals,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Fitted400":
        model = cls(math.inf if d["half_life_days"] is None else d["half_life_days"])
        model.coefs = d["coefs"]
        model.counts = d["counts"]
        model.intervals = {k: tuple(v) for k, v in d["intervals"].items()}
        return model

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_dict(), indent=1, sort_keys=True))

    @classmethod
    def load(cls, path: Path) -> "Fitted400":
        return cls.from_dict(json.loads(Path(path).read_text()))
